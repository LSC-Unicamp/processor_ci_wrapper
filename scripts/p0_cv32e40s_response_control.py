"""One disposable A-plus-store-response CV32E40S passive RVFI control."""
from __future__ import annotations

import gzip
import json
import resource
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True
import p0_cv32e40s_passive_rvfi as passive

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/p0a-cv32e40s-response-control-checkpoint.json.gz'
BASELINE = ROOT / 'docs/p0a-cv32e40s-passive-rvfi-checkpoint.json.gz'
POST_WRITE = ROOT / 'docs/p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz'
BASELINE_SHA256 = 'a9c6293d295d42b6b70ce12a821fab447def15fda4308c8e0ceef8da21a276bf'
POST_WRITE_SHA256 = 'cc5425318020c0722a441db63816a61a96280c10fdea815e4209625bf4fd6cf5'
D_REPORT = ROOT / 'docs/p0a-cv32e40s-fence-control-checkpoint.json.gz'
D_REPORT_SHA256 = 'cbdeb24b49ca8819452d48ce9e1e6782c983ce8823e3697da0ea55a79966f2a2'
PASSIVE_SCRIPT_SHA256 = '802c732f4d4a29e4d67a63fb1c07a0988fe8dc8bfdc28c6f3a0ba9b82fc2a69d'
OLD = b'data_rvalid_q <= data_mem_cyc && !data_mem_we && _data_mem_ack;'
NEW = b'data_rvalid_q <= data_mem_cyc && _data_mem_ack;'


def derive() -> tuple:
    if (passive.sha(BASELINE.read_bytes()) != BASELINE_SHA256 or
            passive.sha(POST_WRITE.read_bytes()) != POST_WRITE_SHA256 or
            passive.sha(Path(passive.__file__).read_bytes()) != PASSIVE_SCRIPT_SHA256 or
            passive.sha(D_REPORT.read_bytes()) != D_REPORT_SHA256):
        raise RuntimeError('accepted passive RVFI evidence drifted')
    baseline = json.loads(gzip.decompress(BASELINE.read_bytes()))
    post = json.loads(gzip.decompress(POST_WRITE.read_bytes()))
    d_report = json.loads(gzip.decompress(D_REPORT.read_bytes()))
    if baseline['status'] != 'captured' or post['status'] != 'captured' or d_report['status'] != 'captured':
        raise RuntimeError('accepted report status changed')
    actual, wrappers, image, top, _, tohost, files, includes = passive.preflight()
    a, b, c = wrappers['A'], wrappers['B'], wrappers['C']
    if (passive.sha(a) != baseline['variants']['A']['wrapper_sha256'] or
            passive.sha(b) != baseline['variants']['B']['wrapper_sha256'] or
            passive.sha(c) != post['variants']['C']['wrapper_sha256'] or
            passive.sha(top.encode()) != post['private_top_sha256'] or
            passive.sha(image) != post['image_sha256'] or
            files != post['selected_files'] or includes != post['includes']):
        raise RuntimeError('B/C source, top, or image pins changed')
    if a.count(OLD) != 1 or b.count(NEW) != 1:
        raise RuntimeError('store response source marker changed')
    e = a.replace(OLD, NEW)
    if e != b:
        raise RuntimeError('E does not exactly match accepted B wrapper')
    before, after = a.splitlines(keepends=True), e.splitlines(keepends=True)
    differences = [i for i, (left, right) in enumerate(zip(before, after), 1) if left != right]
    if len(before) != len(after) or len(differences) != 1:
        raise RuntimeError('E differs from A in more than one line')
    if passive.sha(e) != 'a2f5c65d16837c352d3afa9313c2234713ba7605c0a3f4e172445450c16c1b82':
        raise RuntimeError('E wrapper hash changed')
    plain_cpp = passive.prior.preflight()[4]
    cpp = passive.monitor_cpp_after_tohost(plain_cpp, tohost)
    if passive.sha(cpp.encode()) != post['private_cpp_sha256']:
        raise RuntimeError('post-write C++ harness changed')
    return actual, a, b, c, e, image, top, cpp, tohost, files, includes, differences[0], baseline, post, d_report


def run() -> int:
    if REPORT.exists():
        raise RuntimeError('E report already exists; refusing to overwrite evidence')
    actual, a, b, c, e, image, top, cpp, tohost, files, includes, line, baseline, post, d_report = derive()
    result = {
        'schema': 'p0a-cv32e40s-response-control/v1', 'status': 'unavailable',
        'script_sha256': passive.sha(Path(__file__).read_bytes()),
        'baseline_sha256': BASELINE_SHA256, 'post_write_sha256': POST_WRITE_SHA256,
        'd_report_sha256': D_REPORT_SHA256,
        'pins': actual, 'wrapper': {'A_sha256': passive.sha(a), 'B_sha256': passive.sha(b),
                                   'C_sha256': passive.sha(c),
                                   'E_sha256': passive.sha(e), 'changed_line_1based': line,
                                   'before': a.splitlines()[line - 1].decode(),
                                   'after': e.splitlines()[line - 1].decode()},
        'private_top_sha256': passive.sha(top.encode()),
        'private_cpp_sha256': passive.sha(cpp.encode()),
        'image_sha256': passive.sha(image), 'selected_files': files, 'includes': includes,
        'p0_a': 'open', 'p1_c': 'open',
    }
    try:
        gate = passive.gate_resources()
        with tempfile.TemporaryDirectory(prefix='p0-cv32e40s-response-control-') as temp:
            work = Path(temp) / 'E'
            shutil.copytree(passive.prior.INTERNAL, work / 'internal')
            (work / 'internal/memory.hex').write_bytes(image)
            (work / 'internal/verification_top.sv').write_text(top)
            (work / 'internal/soc_main.cpp').write_text(cpp)
            wrapper = work / 'cv32e40s.sv'
            wrapper.write_bytes(e)

            module = types.ModuleType('core')
            module.__path__ = [str(passive.prior.BENCH / 'tools/wrappers/core')]
            module.BUILD_DIR = str(work / 'build')
            module.INTERNAL_DIR = str(work / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(passive.prior.BENCH / 'tools/wrappers'))
            from core import hdl_process
            base_capture = hdl_process._run_capture
            variant = {'resource_gate': gate, 'commands': []}
            result['E'] = variant

            def recorded(cmd, cwd, env=None, timeout=None):
                if timeout != 120:
                    raise RuntimeError('command timeout drifted')
                passive.gate_resources()
                entry = {'argv': [str(part) for part in cmd], 'cwd': str(cwd),
                         'timeout_seconds': timeout}
                variant['commands'].append(entry)
                start = time.monotonic()
                proc = base_capture(cmd, cwd, env=env, timeout=timeout)
                entry.update(returncode=proc.returncode, elapsed_seconds=round(time.monotonic()-start, 3),
                             cumulative_child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                             stdout_sha256=passive.sha(proc.stdout.encode()),
                             stderr_sha256=passive.sha(proc.stderr.encode()),
                             stdout_tail=proc.stdout[-1000:], stderr_tail=proc.stderr[-1000:])
                if len(variant['commands']) == 2:
                    variant.update(passive.parse_retire(proc.stdout))
                    variant['prior_parser'] = passive.prior.parse_run(proc.stdout)
                return proc

            hdl_process._run_capture = recorded
            hdl_process.BUILD_DIR = module.BUILD_DIR
            hdl_process.INTERNAL_DIR = module.INTERNAL_DIR
            hdl_process.EXPECTED_SIGNATURE = (tohost, 1)
            outcome = hdl_process.validate_wrapper_simulation(
                'cv32e40s', files, includes, wrapper_path=wrapper,
                config_path=passive.prior.CONFIG, second_memory=True,
                build_dir=work / 'build', simulation_cycles=2000000,
                trace_all_transactions=True, timeout=120,
                memory_file=work / 'internal/memory.hex')
            variant.update(status=outcome['status'], stage=outcome['stage'],
                           reason=outcome['reason'][:1000],
                           scratch_bytes=sum(p.stat().st_size for p in work.rglob('*') if p.is_file()))
            if len(variant['commands']) == 2 and all(cmd['returncode'] == 0 for cmd in variant['commands']):
                a_retired = baseline['variants']['A']['retired']
                b_retired = baseline['variants']['B']['retired']
                c_retired = post['variants']['C']['retired']
                d_retired = d_report['D']['retired']
                e_retired = variant['retired']
                result['comparison'] = {
                    'A_retirements': len(a_retired), 'B_retirements': len(b_retired),
                    'C_retirements': len(c_retired), 'D_retirements': len(d_retired),
                    'E_retirements': len(e_retired),
                    'A_is_E_prefix': e_retired[:len(a_retired)] == a_retired,
                    'E_vs_B': passive.compare_prefix(e_retired, b_retired),
                    'E_vs_D': passive.compare_prefix(e_retired, d_retired),
                    'E_vs_C': passive.compare_prefix(e_retired, c_retired),
                    'E_progresses_beyond_A': len(e_retired) > len(a_retired),
                    'E_tohost_word': variant['terminal_bound_snapshot']['tohost_word'],
                    'E_retired_tohost_writes': [event for event in variant['retired_mem_writes']
                                                if event['address'].lower() == f'{tohost:08x}'],
                }
                result['status'] = 'captured'
            else:
                result['reason'] = 'E compile or runtime unavailable'
    except Exception as error:
        result['reason'] = f'{type(error).__name__}: {error}'
    REPORT.write_bytes(gzip.compress((json.dumps(result, indent=2)+'\n').encode(),
                                     compresslevel=9, mtime=0))
    return 0 if result['status'] == 'captured' else 1


if __name__ == '__main__':
    if sys.argv[1:] == ['--preflight']:
        _, a, b, c, e, image, top, cpp, _, files, _, line, _, _, _ = derive()
        print(json.dumps({'A_sha256': passive.sha(a), 'B_sha256': passive.sha(b),
                          'C_sha256': passive.sha(c), 'E_sha256': passive.sha(e),
                          'changed_line': line, 'E_equals_B': e == b,
                          'image_sha256': passive.sha(image),
                          'top_sha256': passive.sha(top.encode()),
                          'cpp_sha256': passive.sha(cpp.encode()),
                          'selected_files': files}, indent=2))
    elif not sys.argv[1:]:
        raise SystemExit(run())
    else:
        raise SystemExit('usage: p0_cv32e40s_response_control.py [--preflight]')
