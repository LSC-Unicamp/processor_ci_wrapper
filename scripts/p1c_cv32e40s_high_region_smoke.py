"""Old eight-word CV32E40S signature smoke for the private high-region mutant."""
from __future__ import annotations

import argparse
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
import p1c_cv32e40s_high_region_lane as candidate

SHA_SMOKE = '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--bench-root', type=Path, required=True)
    ap.add_argument('--tools-root', type=Path, required=True)
    ap.add_argument('--report', type=Path, required=True)
    args = ap.parse_args()
    bench = args.bench_root.resolve()
    tools = args.tools_root.resolve()
    passive = candidate.diagnostic.passive
    prior = passive.prior
    prior.BENCH = bench
    prior.CORE = bench / 'cores/cv32e40s'
    prior.INTERNAL = tools / 'internal'
    prior.CONFIG = bench / 'config/cores/cv32e40s.json'
    pins, wrappers, _, _, _, _, _ = prior.preflight()
    old, new = candidate.diagnostic.OLD, candidate.diagnostic.NEW
    assert wrappers['C'].count(old) == 1
    mutant = wrappers['C'].replace(old, new)
    smoke = (prior.INTERNAL / 'memory.hex').read_bytes()
    assert sha(smoke) == SHA_SMOKE
    words = [int(word, 16) for word in smoke.decode().split()]
    assert len(words) == 8 and words[0] == 0x00500593 and words[4] == 0x02b02e23
    assert all((word & 0x7f) != 0x03 for word in words)
    config = json.loads(prior.CONFIG.read_text())
    files = [str(prior.CORE / name) for name in (config.get('sim_files') or config['files'])]
    includes = [f'-I{prior.CORE}'] + [f'-I{prior.CORE / name}' for name in config['include_dirs']]
    report = {'schema': 'p1c-cv32e40s-high-region-signature-smoke/v1',
              'status': 'unavailable', 'pins': pins,
              'mutant_wrapper_sha256': sha(mutant), 'smoke_image_sha256': SHA_SMOKE,
              'selected_files': files, 'includes': includes,
              'tool_hdl_process_sha256': sha((tools / 'core/hdl_process.py').read_bytes()),
              'expected_write': {'address': '0000003c', 'data': '00000005'},
              'commands': []}
    try:
        report['resource_gate'] = passive.gate_resources()
        with tempfile.TemporaryDirectory(prefix='p1c-cv32-high-smoke-') as tmp:
            work = Path(tmp)
            shutil.copytree(prior.INTERNAL, work / 'internal')
            wrapper = work / 'cv32e40s.sv'
            wrapper.write_bytes(mutant)
            module = types.ModuleType('core')
            module.__path__ = [str(tools / 'core')]
            module.BUILD_DIR = str(work / 'build')
            module.INTERNAL_DIR = str(work / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(tools))
            from core import hdl_process
            hdl_process.BUILD_DIR = module.BUILD_DIR
            hdl_process.INTERNAL_DIR = module.INTERNAL_DIR
            hdl_process.EXPECTED_SIGNATURE = (0x3c, 5)
            base_capture = hdl_process._run_capture

            def recorded(command, cwd, env=None, timeout=None):
                if timeout != 120:
                    raise RuntimeError('timeout changed')
                passive.gate_resources()
                entry = {'argv': [str(part) for part in command], 'cwd': str(cwd),
                         'timeout_seconds': timeout}
                report['commands'].append(entry)
                start = time.monotonic()
                process = base_capture(command, cwd, env=env, timeout=timeout)
                entry.update(returncode=process.returncode,
                             elapsed_seconds=round(time.monotonic() - start, 3),
                             child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                             stdout_sha256=sha(process.stdout.encode()),
                             stderr_sha256=sha(process.stderr.encode()))
                if len(report['commands']) == 2:
                    report['run_stdout'] = process.stdout[-8000:]
                    report['run_stderr'] = process.stderr[-3000:]
                return process

            hdl_process._run_capture = recorded
            outcome = hdl_process.validate_wrapper_simulation(
                'cv32e40s', files, includes, wrapper_path=wrapper, config_path=prior.CONFIG,
                second_memory=True, build_dir=work / 'build', simulation_cycles=4000,
                trace_all_transactions=True, timeout=120)
            report['validator'] = {key: outcome[key] for key in ('status', 'stage', 'reason')}
            report['scratch_bytes'] = sum(path.stat().st_size for path in work.rglob('*') if path.is_file())
            report['status'] = 'pass' if outcome['status'] == 'pass' else 'failed'
    except Exception as error:
        report['reason'] = f'{type(error).__name__}: {error}'
    args.report.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: report.get(key) for key in ('status', 'reason', 'resource_gate',
                                                      'validator', 'commands', 'scratch_bytes')}, indent=2))
    return 0 if report['status'] == 'pass' else 1


if __name__ == '__main__':
    raise SystemExit(main())
