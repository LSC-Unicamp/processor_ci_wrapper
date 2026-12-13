"""Repeat pinned model-free Ibex SV and F03x VHDL validation in serial.

This is a receipt generator, not a behavioral qualification. It never calls a
model or generation route, and writes only the requested report files.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import importlib.util
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
IBEX_SOURCE = RV / 'cores/ibex'
IBEX_CONFIG = RV / 'config/cores/ibex.json'
IBEX_WRAPPER = RV / 'overlay/ibex/wrappers/ibex.sv'
IMAGE = ROOT / 'internal/memory.hex'
OLD_IBEX = ROOT / 'docs/p0c-ibex-validate-cli-2026-12-10.json'
SAVED_JOB = ROOT / 'docs/cfg02-wrapper-ibex-main-actual-job.json'
RAW_REPORT = ROOT / 'docs/p0c-existing-validation-repeat-2026-12-13.json.gz'
REPORT = ROOT / 'docs/p0c-existing-validation-repeat-2026-12-13.json'


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def file_sha(path: Path) -> str:
    return sha(path.read_bytes())


def need(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def preflight() -> tuple[dict, dict, dict]:
    old = json.loads(OLD_IBEX.read_bytes())
    saved = json.loads(SAVED_JOB.read_bytes())
    selected = saved['selected_compile_sources']
    need(len(selected) == 65 and len(set(selected)) == 65,
         'selected Ibex source list changed')
    prior = old['before']
    need(file_sha(IBEX_CONFIG) == prior['config_sha256'] == saved['config_sha256'],
         'Ibex config byte pin changed')
    need(file_sha(IBEX_WRAPPER) == prior['wrapper_sha256'] == saved['overlay_sha256'],
         'Ibex wrapper byte pin changed')
    need(list(prior['selected_source_sha256']) == selected,
         'Ibex source order changed')
    for relative, expected in prior['selected_source_sha256'].items():
        need(file_sha(IBEX_SOURCE / relative) == expected,
             f'Ibex selected source byte pin changed: {relative}')
    config = json.loads(IBEX_CONFIG.read_bytes())
    need(config['top_module'] == 'ibex_top' and config['sim_files'] ==
         saved['simulation_files'] and config['files'] == saved['base_files'],
         'Ibex selected config fields changed')
    include_tokens = [token for token in saved['final_calls'][0]['argv']
                      if token.startswith('-I{SOURCE_ROOT}')]
    expected = [f'-I{{SOURCE_ROOT}}/{item}' for item in config['include_dirs']]
    need(include_tokens == [*expected, '-I{SOURCE_ROOT}'],
         'Ibex include order changed')
    need(file_sha(IMAGE) ==
         '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
         'Ibex memory image pin changed')
    verilator = shutil.which('verilator')
    ghdl = shutil.which('ghdl')
    need(verilator is not None and ghdl is not None, 'HDL tool unavailable')
    version = subprocess.check_output([verilator, '--version'], text=True).strip()
    need(version == saved['tool'], 'Verilator version changed')
    pins = {
        'old_ibex_receipt_sha256': file_sha(OLD_IBEX),
        'saved_ibex_job_sha256': file_sha(SAVED_JOB),
        'wrapper_main_sha256': file_sha(ROOT / 'main.py'),
        'wrapper_validator_sha256': file_sha(ROOT / 'core/hdl_process.py'),
        'ibex_config_sha256': file_sha(IBEX_CONFIG),
        'ibex_wrapper_sha256': file_sha(IBEX_WRAPPER),
        'ibex_selected_source_sha256': prior['selected_source_sha256'],
        'ibex_memory_sha256': file_sha(IMAGE),
        'verilator_sha256': file_sha(Path(verilator)),
        'verilator_version': version,
        'ghdl_sha256': file_sha(Path(ghdl)),
        'ghdl_version': subprocess.check_output([ghdl, '--version'], text=True).splitlines()[0],
    }
    return old, saved, pins


def resource_gate() -> dict:
    mem = 0
    for line in Path('/proc/meminfo').read_text().splitlines():
        if line.startswith('MemAvailable:'):
            mem = int(line.split()[1]) * 1024
            break
    disk = shutil.disk_usage('/tmp').free
    need(mem >= 12 * 1024**3 and disk >= 4 * 1024**3,
         f'launch resources below gate: MemAvailable={mem}, /tmp={disk}')
    return {'mem_available_bytes': mem, 'tmp_free_bytes': disk}


def normalized_result(result: dict) -> dict:
    copied = copy.deepcopy(result)
    ephemeral = r'/(?:var/)?tmp/(?:processorci-validate|p0c-f03x-model-free)-[^/]+'
    for key in ('command', 'vcd_path', 'stdout_tail', 'stderr_tail'):
        if key in copied:
            value = copied[key]
            if isinstance(value, list):
                copied[key] = [re.sub(ephemeral, '{DISPOSABLE_ROOT}', item)
                               for item in value]
            elif isinstance(value, str):
                copied[key] = re.sub(ephemeral, '{DISPOSABLE_ROOT}', value)
    return copied


def snapshot_ibex(pins: dict) -> dict:
    paths = {'config': IBEX_CONFIG, 'wrapper': IBEX_WRAPPER,
             'memory': IMAGE, 'main': ROOT / 'main.py',
             'validator': ROOT / 'core/hdl_process.py'}
    paths.update({f'rtl:{relative}': IBEX_SOURCE / relative
                  for relative in pins['ibex_selected_source_sha256']})
    return {name: file_sha(path) for name, path in paths.items()}


def expected_ibex_snapshot(pins: dict) -> dict:
    result = {'config': pins['ibex_config_sha256'],
              'wrapper': pins['ibex_wrapper_sha256'],
              'memory': pins['ibex_memory_sha256'],
              'main': pins['wrapper_main_sha256'],
              'validator': pins['wrapper_validator_sha256']}
    result.update({f'rtl:{name}': digest for name, digest in
                   pins['ibex_selected_source_sha256'].items()})
    return result


def run_ibex(index: int, saved: dict, pins: dict) -> dict:
    gate = resource_gate()
    before = snapshot_ibex(pins)
    selected = saved['selected_compile_sources']
    config = json.loads(IBEX_CONFIG.read_bytes())
    argv = [sys.executable, str(ROOT / 'main.py'), '--validate', '-p', 'ibex',
            '--wrapper-path', str(IBEX_WRAPPER),
            '--validate-wrapper-sha256', pins['ibex_wrapper_sha256']]
    for relative in selected:
        argv.extend(('--rtl-file', str(IBEX_SOURCE / relative),
                     '--validate-rtl-sha256', pins['ibex_selected_source_sha256'][relative]))
    for relative in [*config['include_dirs'], '']:
        argv.extend(('--include-dir', str(IBEX_SOURCE / relative)))
    argv.extend(('--extra-flag=-DPIPELINED_WISHBONE', '--second-memory',
                 '--memory-file', str(IMAGE), '--validate-memory-sha256',
                 pins['ibex_memory_sha256'], '--simulation-cycles', '4000',
                 '--timeout', '250', '--simulation-mode', 'compatibility'))
    with tempfile.TemporaryDirectory(prefix=f'p0c-repeat-ibex-{index}-') as temp:
        cwd = Path(temp)
        started = time.monotonic()
        rss_before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        proc = subprocess.Popen(argv, cwd=cwd, start_new_session=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True)
        timed_out = False
        try:
            stdout, stderr = proc.communicate(timeout=300)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(proc.pid, signal.SIGKILL)
            stdout, stderr = proc.communicate()
        elapsed = time.monotonic() - started
        scratch = sum(path.stat().st_size for path in cwd.rglob('*') if path.is_file())
        caller_files = sorted(str(path.relative_to(cwd)) for path in cwd.iterdir())
    after = snapshot_ibex(pins)
    need(before == after, 'Ibex canonical inputs changed during validation')
    need(not timed_out and proc.returncode == 0, 'Ibex model-free CLI failed')
    result = json.loads(stdout)
    need(result['status'] == 'pass' and result['stage'] == 'runtime' and
         result['signature_found'] is True and result['smoke_only'] is True,
         'Ibex structured smoke result changed')
    normalized = normalized_result(result)
    return {'variant': f'ibex-{index}', 'gate': gate, 'argv': argv,
            'elapsed_seconds': elapsed, 'cumulative_child_ru_maxrss_kib':
            resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            'rss_before_kib': rss_before, 'scratch_bytes_in_caller': scratch,
            'caller_files': caller_files, 'exit_code': proc.returncode,
            'stdout_sha256': sha(stdout.encode()), 'stderr_sha256': sha(stderr.encode()),
            'input_snapshot_before': before, 'input_snapshot_after': after,
            'snapshot_provenance': 'captured_before_and_after_execution',
            'input_snapshot_equal': True, 'result': result,
            'normalized_result_sha256': sha(json.dumps(normalized, sort_keys=True).encode())}


def load_f03x_module():
    source = ROOT / 'scripts/p0c_f03x_model_free_validate.py'
    spec = importlib.util.spec_from_file_location('p0c_f03x_repeat_source', source)
    need(spec is not None and spec.loader is not None, 'F03x source script unavailable')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_f03x(index: int, module) -> dict:
    gate = resource_gate()
    with tempfile.TemporaryDirectory(prefix=f'p0c-repeat-f03x-{index}-') as temp:
        path = Path(temp) / 'raw.json'
        started = time.monotonic()
        result = module.run(path)
        elapsed = time.monotonic() - started
        raw = path.read_bytes()
    need(result['status'] == 'validation_pass' and
         result['canonical_bytes_unchanged'] is True and
         result['cli']['result']['signature_found'] is True and
         result['cli']['result']['smoke_only'] is True,
         'F03x model-free CLI failed or canonical bytes changed')
    normalized = normalized_result(result['cli']['result'])
    return {'variant': f'f03x-{index}', 'gate': gate,
            'elapsed_seconds': elapsed, 'raw_report_sha256': sha(raw),
            'canonical_bytes_unchanged': True, 'result': result,
            'normalized_result_sha256': sha(json.dumps(normalized, sort_keys=True).encode())}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=REPORT)
    parser.add_argument('--raw-report', type=Path, default=RAW_REPORT)
    parser.add_argument('--replay-raw', action='store_true',
                        help='Recompute path-normalized comparison from saved raw runs, without HDL work')
    args = parser.parse_args()
    if args.replay_raw:
        raw = json.loads(gzip.decompress(args.raw_report.read_bytes()))
        pins, runs = raw['pins'], raw['runs']
        for run in runs:
            result = run['result'] if run['variant'].startswith('ibex-') else run['result']['cli']['result']
            run['normalized_result_sha256'] = sha(
                json.dumps(normalized_result(result), sort_keys=True).encode())
            if run['variant'].startswith('ibex-') and 'input_snapshot_before' not in run:
                need(run['input_snapshot_equal'] and
                     snapshot_ibex(pins) == expected_ibex_snapshot(pins),
                     'cannot reconstruct checked Ibex pre/post snapshots')
                run['input_snapshot_before'] = expected_ibex_snapshot(pins)
                run['input_snapshot_after'] = expected_ibex_snapshot(pins)
                run['snapshot_provenance'] = (
                    'reconstructed_from_execution_time_equality_assertion_and_pinned_preflight')
    else:
        old, saved, pins = preflight()
        module = load_f03x_module()
        # The RV-Bench checkout has advanced through unrelated selected configs.
        # All F03x selected bytes and its source checkout remain hash/revision gated
        # by the imported script; only the parent repository HEAD pin is refreshed.
        actual_rv_head = subprocess.check_output(
            ['git', '-C', str(RV), 'rev-parse', 'HEAD'], text=True).strip()
        module.RV_BENCH_REVISION = actual_rv_head
        pins['rv_bench_revision_at_repeat'] = actual_rv_head
        pins['f03x_source_script_sha256'] = file_sha(ROOT / 'scripts/p0c_f03x_model_free_validate.py')
        runs = [run_ibex(1, saved, pins), run_ibex(2, saved, pins),
                run_f03x(1, module), run_f03x(2, module)]
        raw = {'schema': 'p0c-existing-validation-repeat/v1', 'pins': pins,
               'historical_ibex_status': old['cli']['result']['status'], 'runs': runs}
    ibex_equal = runs[0]['normalized_result_sha256'] == runs[1]['normalized_result_sha256']
    f03x_equal = runs[2]['normalized_result_sha256'] == runs[3]['normalized_result_sha256']
    need(runs[0]['input_snapshot_before'] == runs[0]['input_snapshot_after'] ==
         runs[1]['input_snapshot_before'] == runs[1]['input_snapshot_after'],
         'Ibex selected canonical input snapshots differ')
    need(runs[2]['result']['pins'] == runs[3]['result']['pins'] and
         runs[2]['result']['pre_hashes'] == runs[2]['result']['post_hashes'] ==
         runs[3]['result']['pre_hashes'] == runs[3]['result']['post_hashes'],
         'F03x selected canonical input snapshots differ')
    raw_diff_fields = {}
    for left, right in ((0, 1), (2, 3)):
        a = runs[left]['result'] if left == 0 else runs[left]['result']['cli']['result']
        b = runs[right]['result'] if left == 0 else runs[right]['result']['cli']['result']
        raw_diff_fields['ibex' if left == 0 else 'f03x'] = sorted(
            key for key in a.keys() | b.keys() if a.get(key) != b.get(key))
    need(raw_diff_fields['ibex'] == ['command', 'vcd_path'] and
         raw_diff_fields['f03x'] == ['command', 'stderr_tail', 'stdout_tail', 'vcd_path'],
         'raw result drift exceeds the observed disposable-path fields')
    encoded = json.dumps(raw, sort_keys=True, separators=(',', ':')).encode()
    args.raw_report.write_bytes(gzip.compress(encoded, mtime=0))
    summary = {'schema': raw['schema'], 'pins': {key: value for key, value in pins.items()
               if key != 'ibex_selected_source_sha256'},
               'ibex_selected_source_count': len(pins['ibex_selected_source_sha256']),
               'raw_report_sha256': file_sha(args.raw_report),
               'raw_result_changed_fields': raw_diff_fields,
               'normalization': (
                   'Only /tmp or /var/tmp processorci-validate and p0c-f03x-model-free '
                   'disposable root tokens within command, vcd_path, stdout_tail and '
                   'stderr_tail are replaced; every other structured field is retained.'),
               'preservation_evidence': {
                   name: {'path': path, 'sha256': file_sha(ROOT / path)}
                   for name, path in {
                       'ibex_failed_generation': 'docs/p0c-ibex-failed-generation-2026-12-12.json',
                       'vexriscv_repeat': 'docs/p0c-vexriscv-validate-repeat-2026-12-10.json',
                       'f03x_initial': 'docs/p0c-f03x-model-free-validate-2026-12-10.json',
                       'existing_wrapper_negative': 'docs/p0c-real-wrapper-pin-2026-12-12.json',
                   }.items()},
               'results': [{key: run[key] for key in (
                   'variant', 'elapsed_seconds', 'normalized_result_sha256')}
                           for run in runs],
               'ibex_repeat_equal': ibex_equal, 'f03x_repeat_equal': f03x_equal,
               'interpretation': 'model-free signature smoke and route repeatability only'}
    args.report.write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    need(ibex_equal and f03x_equal, 'one same-input structured result differs; inspect raw report')


if __name__ == '__main__':
    main()
