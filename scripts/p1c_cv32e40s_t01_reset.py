"""One pinned real CV32E40S ACT I-sw reset-reassertion diagnostic."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import p1c_cv32e40s_act_breadth as breadth


ROOT = Path(__file__).resolve().parents[1]
RUNNER_SHA256 = '0bfbdec50949f8ed71d03e8f0c20d28158569282734be5c68b5e13ed7bc245a4'
BASELINE_SHA256 = '9bb440c9eabddebbb44e0deac097a750d62ef05ba75b8a1865ac6e8957014324'
BASELINE = ROOT / 'docs/p1c-act-I-sw-00-corrected-map-2026-12-13.json.gz'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


ORIGINAL_TOP = breadth.observed_top
ORIGINAL_CPP = breadth.passive.monitor_cpp_after_tohost


def reset_top(base: str, tohost: int) -> str:
    top = ORIGINAL_TOP(base, tohost)
    observer = r'''
  // Sample bus activity while reset is asserted; the normal edge monitor
  // deliberately gates on rst_n and would otherwise hide these events.
  always @(posedge clk) if (!rst_n) begin
    $display("RESET_SAMPLE:%0d,%b,%b,%b,%b,%b,%b", edge_tick,
      core_cyc, core_stb, core_ack, data_mem_cyc, data_mem_stb, data_mem_we);
    if (data_mem_cyc && data_mem_stb && data_mem_we)
      $display("RESET_WRITE:%0d,%08x,%01x,%08x", edge_tick,
        data_mem_addr, data_mem_sel, data_mem_data_out);
    if (data_mem_cyc && data_mem_stb && data_mem_ack)
      $display("RESET_DATA_ACCEPT:%0d,%08x", edge_tick, data_mem_addr);
  end
  always @(negedge clk) if (!rst_n &&
      (ptop.instr_rvalid_q || ptop.data_rvalid_q))
    $display("RESET_RESPONSE:%b,%b", ptop.instr_rvalid_q, ptop.data_rvalid_q);
'''
    return breadth.replace_once(top, '\nendmodule', observer + '\nendmodule')


def reset_cpp(cpp: str, tohost: int) -> str:
    cpp = ORIGINAL_CPP(cpp, tohost)
    old = '    if (cycle == 10) top.rst_n = 1;'
    new = '''    if (cycle == 10) { top.rst_n = 1; std::printf("RESET_MARK:10,1\\n"); }
    if (cycle == 41) { top.rst_n = 0; std::printf("RESET_MARK:41,0\\n"); }
    if (cycle == 53) { top.rst_n = 1; std::printf("RESET_MARK:53,1\\n"); }'''
    return breadth.replace_once(cpp, old, new)


def classify(raw: str, report: dict, baseline: dict) -> dict:
    lines = raw.splitlines()
    marks = [line for line in lines if line.startswith('RESET_MARK:')]
    reset_samples = [line for line in lines if line.startswith('RESET_SAMPLE:')]
    reset_writes = [line for line in lines if line.startswith('RESET_WRITE:')]
    reset_accepts = [line for line in lines if line.startswith('RESET_DATA_ACCEPT:')]
    reset_responses = [line for line in lines if line.startswith('RESET_RESPONSE:')]
    core = report.get('response_edges', {}).get('core', [])
    data = report.get('response_edges', {}).get('data', [])
    early_core = [edge for edge in core if edge['tick'] <= 20]
    restart_core = [edge for edge in core if edge['tick'] >= 27]
    early_data = [edge for edge in data if edge['tick'] <= 26]
    expected_core = [edge['address'] for edge in baseline['response_edges']['core']]
    observed_core = [edge['address'] for edge in restart_core]
    data_fields = lambda rows: [(x['write'], x['address'], x['mask'], x['wdata'], x['rdata']) for x in rows]
    expected_data = data_fields(baseline['response_edges']['data'])
    observed_data = data_fields(data)
    baseline_gpr = baseline.get('architectural_gpr_32')
    report_gpr = report.get('architectural_gpr_32')
    checks = {
        'markers_exact': marks == ['RESET_MARK:10,1', 'RESET_MARK:41,0', 'RESET_MARK:53,1'],
        'reset_sampled_on_clock': len(reset_samples) >= 11,
        'no_reset_write': not reset_writes,
        'no_reset_data_accept': not reset_accepts,
        'no_reset_response': not reset_responses,
        'pre_reset_fetch_seen': bool(early_core),
        'no_data_before_restart': not early_data,
        'restart_fetch_at_base': bool(restart_core) and restart_core[0]['address'] == 0,
        'restart_fetch_addresses_match': observed_core == expected_core,
        'post_restart_data_fields_match': observed_data == expected_data,
        'terminal_gpr_match': report_gpr == baseline_gpr,
        'terminal_tohost_pass': report.get('terminal_bound_snapshot', {}).get('tohost_word') == '00000001',
        'full_sail_signature_match': report.get('reference_image_comparison', {}).get('first_signature_mismatch') is None,
        'runner_completed': report.get('status') == 'captured_completion',
    }
    return {'status': 'pass' if all(checks.values()) else 'first_mismatch',
            'checks': checks, 'first_failed_check': next((k for k, v in checks.items() if not v), None),
            'reset_sample_count': len(reset_samples), 'reset_writes': reset_writes[:3],
            'reset_accepts': reset_accepts[:3], 'reset_responses': reset_responses[:3],
            'pre_reset_core_accepts': len(early_core), 'post_restart_core_accepts': len(restart_core),
            'pre_restart_data_accepts': len(early_data), 'post_restart_data_accepts': len(data),
            'first_post_restart_fetch': restart_core[0] if restart_core else None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--bench-root', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    if sha(Path(breadth.__file__).read_bytes()) != RUNNER_SHA256:
        raise RuntimeError('pinned ACT breadth runner changed')
    if sha(BASELINE.read_bytes()) != BASELINE_SHA256:
        raise RuntimeError('pinned corrected-map I-sw baseline changed')
    manifest, cases, *_ = breadth.preflight(args.bench_root.resolve())
    if cases['I-sw-00']['image_sha256'] != manifest['cases']['I-sw-00']['image_sha256']:
        raise RuntimeError('I-sw image changed')
    breadth.observed_top = reset_top
    breadth.passive.monitor_cpp_after_tohost = reset_cpp
    outcome = breadth.run_case(args.bench_root.resolve(), 'I-sw-00', args.output.resolve())
    raw_path = args.output.with_suffix('.stdout.gz')
    report = json.loads(gzip.decompress(args.output.read_bytes()))
    raw = gzip.decompress(raw_path.read_bytes()).decode()
    baseline = json.loads(gzip.decompress(BASELINE.read_bytes()))
    decision = classify(raw, report, baseline)
    decision.update(schema='p1c-cv32e40s-t01-reset-decision/v1',
                    report_sha256=sha(args.output.read_bytes()),
                    stdout_sha256=sha(raw_path.read_bytes()),
                    baseline_sha256=BASELINE_SHA256, runner_sha256=RUNNER_SHA256,
                    reset_schedule_half_cycles=[10, 41, 53])
    decision_path = args.output.with_suffix('.decision.json')
    decision_path.write_text(json.dumps(decision, indent=2) + '\n')
    print(json.dumps({'runner_exit': outcome, 'decision': decision['status'],
                      'first_failed_check': decision['first_failed_check']}))
    return 0 if outcome == 0 and decision['status'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
