"""One private real-core ACT diagnostic for a returned-data lane defect."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import resource
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv32e40s_passive_rvfi as passive
from scripts.qualification.support import act_memory_map as act_map

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'docs/p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz'
REFERENCE_SHA256 = 'cc5425318020c0722a441db63816a61a96280c10fdea815e4209625bf4fd6cf5'
ACT_MAP_HELPER_SHA256 = '86a2b6105363352b4c7831dbe0af5a7a08c008f4845d8f0b3717f77faa318806'
OLD = b'data_rdata_q <= _data_mem_data_in;'
NEW = b'data_rdata_q <= {_data_mem_data_in[15:0], _data_mem_data_in[31:16]};'


def mutated_wrapper(original: bytes) -> bytes:
    """Apply the selected private fault, with an exact source precondition."""
    if 'MUTATE' in globals():
        return MUTATE(original)
    assert original.count(OLD) == 1
    return original.replace(OLD, NEW)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--bench-root', type=Path, required=True)
    parser.add_argument('--tools-root', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    benchmark = args.bench_root.resolve()
    tools = args.tools_root.resolve()
    prior = passive.prior
    prior.BENCH = benchmark
    prior.CORE = benchmark / 'cores/cv32e40s'
    prior.INTERNAL = tools / 'internal'
    prior.CONFIG = benchmark / 'config/cores/cv32e40s.json'
    assert digest(REFERENCE.read_bytes()) == REFERENCE_SHA256
    pins, wrappers, image, top, cpp, tohost, files, includes = passive.preflight()
    original = wrappers['C']
    mutant = mutated_wrapper(original)
    reference = json.loads(gzip.decompress(REFERENCE.read_bytes()))['variants']['C']
    assert reference['terminal_bound_snapshot']['tohost_word'] == '00000001'
    assert any(row['address'].lower() == f'{tohost:08x}' and row['value'] == '00000001'
               for row in reference['retired_mem_writes'])
    _, _, _, base_top, plain_cpp, _, _ = prior.preflight()
    from run_act4_cv32e40s_rtl import COHERENT_MEMORY
    if digest((ROOT / 'scripts/qualification/support/act_memory_map.py').read_bytes()) != ACT_MAP_HELPER_SHA256:
        raise RuntimeError('ACT memory-map helper drifted')
    if top != passive.monitor_top(base_top, tohost):
        raise RuntimeError('legacy RVFI top differs from pinned ACT base')
    top = passive.monitor_top(act_map.map_private_top(base_top, COHERENT_MEMORY), tohost)
    cpp = passive.monitor_cpp(passive.monitor_cpp_after_tohost(plain_cpp, tohost))
    if 'MONITOR_TOP' in globals():
        top = MONITOR_TOP(top)
    report = {
        'schema': 'p1c-cv32e40s-read-lane-diagnostic/v1',
        'status': 'unavailable', 'pins': pins,
        'reference_report_sha256': REFERENCE_SHA256,
        'reference_wrapper_sha256': digest(original),
        'mutant_wrapper_sha256': digest(mutant),
        'mutant_replacement': globals().get('MUTATION_DESCRIPTION',
                                            {'old': OLD.decode(), 'new': NEW.decode()}),
        'image_sha256': digest(image), 'top_sha256': digest(top.encode()),
        'cpp_sha256': digest(cpp.encode()), 'selected_files': files,
        'includes': includes, 'tohost_address': f'{tohost:08x}',
    }
    try:
        gate = passive.gate_resources()
        report['resource_gate'] = gate
        with tempfile.TemporaryDirectory(prefix='p1c-cv32-read-lane-') as tmp:
            work = Path(tmp)
            shutil.copytree(prior.INTERNAL, work / 'internal')
            (work / 'internal/memory.hex').write_bytes(image)
            (work / 'internal/verification_top.sv').write_text(top)
            (work / 'internal/soc_main.cpp').write_text(cpp)
            wrapper = work / 'cv32e40s.sv'
            wrapper.write_bytes(mutant)

            module = types.ModuleType('core')
            module.__path__ = [str(tools / 'core')]
            module.BUILD_DIR = str(work / 'build')
            module.INTERNAL_DIR = str(work / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(tools))
            from core import hdl_process
            report['tool_hdl_process_sha256'] = digest((tools / 'core/hdl_process.py').read_bytes())
            hdl_process.BUILD_DIR = module.BUILD_DIR
            hdl_process.INTERNAL_DIR = module.INTERNAL_DIR
            hdl_process.EXPECTED_SIGNATURE = (tohost, 1)
            base_capture = hdl_process._run_capture
            report['commands'] = []

            def recorded(command, cwd, env=None, timeout=None):
                if timeout != passive.TIMEOUT_SECONDS:
                    raise RuntimeError('command timeout changed')
                passive.gate_resources()
                entry = {'argv': [str(part) for part in command], 'cwd': str(cwd),
                         'timeout_seconds': timeout}
                report['commands'].append(entry)
                started = time.monotonic()
                process = base_capture(command, cwd, env=env, timeout=timeout)
                entry.update(returncode=process.returncode,
                             elapsed_seconds=round(time.monotonic() - started, 3),
                             child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                             stdout_sha256=digest(process.stdout.encode()),
                             stderr_sha256=digest(process.stderr.encode()))
                if len(report['commands']) == 2:
                    (args.report.with_suffix('.stdout.gz')).write_bytes(
                        gzip.compress(process.stdout.encode(), compresslevel=9, mtime=0))
                    report['rvfi'] = passive.parse_retire(process.stdout)
                    report['bus'] = prior.parse_run(process.stdout)
                    if 'PARSE_EXTRA' in globals():
                        report['edge_monitor'] = PARSE_EXTRA(process.stdout)
                return process

            hdl_process._run_capture = recorded
            outcome = hdl_process.validate_wrapper_simulation(
                'cv32e40s', files, includes, wrapper_path=wrapper, config_path=prior.CONFIG,
                second_memory=True, build_dir=work / 'build', simulation_cycles=2000000,
                trace_all_transactions=True, timeout=passive.TIMEOUT_SECONDS,
                memory_file=work / 'internal/memory.hex')
            report['validator'] = {key: outcome[key] for key in ('status', 'stage', 'reason')}
            report['scratch_bytes'] = sum(path.stat().st_size for path in work.rglob('*') if path.is_file())
            if len(report['commands']) == 2 and all(x['returncode'] == 0 for x in report['commands']):
                result = report['rvfi']
                report['first_retirement_difference'] = passive.compare_prefix(
                    result['retired'], reference['retired'])
                report['first_bus_difference'] = prior.first_difference(
                    report['bus']['accepted_bus_events'], reference['prior_parser']['accepted_bus_events'])
                writes = [row for row in result['retired_mem_writes']
                          if row['address'].lower() == f'{tohost:08x}']
                report['retired_tohost_writes'] = writes
                report['completed_wrong_final'] = bool(
                    writes and result['terminal_bound_snapshot']['tohost_word'] != '00000001'
                    and result['terminal_bound_snapshot']['tohost_word'] == writes[-1]['value'].lower())
                report['status'] = 'measured'
            else:
                report['status'] = 'compile_or_run_failed'
    except Exception as error:
        report['status'] = 'unavailable'
        report['reason'] = f'{type(error).__name__}: {error}'
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: report.get(key) for key in (
        'status', 'reason', 'resource_gate', 'validator', 'first_retirement_difference',
        'first_bus_difference', 'retired_tohost_writes', 'completed_wrong_final')}, indent=2))
    return 0 if report['status'] == 'measured' else 1


if __name__ == '__main__':
    raise SystemExit(main())
