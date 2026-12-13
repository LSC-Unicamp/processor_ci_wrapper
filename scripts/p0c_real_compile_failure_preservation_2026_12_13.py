"""Validate known-good Ibex/F03x destinations, then reject private bad candidates.

The deliberate syntax token is appended only to the disposable staged wrapper
at the real validator boundary. Canonical RTL, config and overlays are read-only.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
import main  # noqa: E402
from core import hdl_process  # noqa: E402
import p0c_repeat_existing_validation_2026_12_13 as repeat  # noqa: E402


RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
REPORT = ROOT / 'docs/p0c-real-compile-failure-preservation-2026-12-13.json'
SENTINEL = 'P0C_INTENTIONAL_SYNTAX_ERROR'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def need(ok: bool, reason: str) -> None:
    if not ok:
        raise AssertionError(reason)


def gate() -> dict:
    available = re.search(r'^MemAvailable:\s+(\d+)',
                          Path('/proc/meminfo').read_text(), re.M)
    mem = int(available.group(1)) * 1024 if available else 0
    disk = shutil.disk_usage('/tmp').free
    need(mem >= 12 * 1024**3 and disk >= 4 * 1024**3,
         f'launch resources below gate: {mem} RAM bytes, {disk} /tmp bytes')
    return {'mem_available_bytes': mem, 'tmp_free_bytes': disk}


def load_f03x():
    source = ROOT / 'scripts/p0c_f03x_model_free_validate.py'
    spec = importlib.util.spec_from_file_location('p0c_f03x_preservation', source)
    need(spec is not None and spec.loader is not None, 'F03x source script absent')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Parent RV-Bench HEAD advanced in unrelated configs. The selected F03x
    # config, overlay, patch, image and source bytes remain checked below.
    module.RV_BENCH_REVISION = subprocess.check_output(
        ['git', '-C', str(RV), 'rev-parse', 'HEAD'], text=True).strip()
    module.verify_pins()
    return module


def canonical_snapshot(profile: str, selected: list[str] | None = None) -> dict:
    if profile == 'ibex':
        source = RV / 'cores/ibex'
        files = {'config': RV / 'config/cores/ibex.json',
                 'overlay': RV / 'overlay/ibex/wrappers/ibex.sv',
                 'image': ROOT / 'internal/memory.hex'}
        files.update({f'rtl:{name}': source / name for name in selected or []})
    else:
        source = RV / 'cores/F03x'
        files = {'config': RV / 'config/cores/F03x.json',
                 'overlay': RV / 'overlay/F03x/wrappers/F03x.vhd',
                 'patch': RV / 'overlay/_repos/F03x/patches/F03x.patch',
                 'image': RV / 'tools/wrappers/internal/memory.hex'}
        files.update({f'rtl:{name}': source / name for name in selected or []})
    return {key: sha(path) for key, path in files.items()}


def private_compile_failure(*, profile: str, destination: Path, source: Path,
                            config_dir: Path, overlay: Path,
                            expected_validation_hashes: list[str],
                            temp: Path) -> dict:
    build = temp / f'{profile}-failed-build'
    build.mkdir()
    observed: dict = {'invocations': 0}
    real_simulate = main.simulate_to_check

    def run_real_compiler(cpu_name, files, flags, candidate_dir, **kwargs):
        observed['invocations'] += 1
        candidate = Path(candidate_dir) / destination.name
        need(candidate.is_file() and candidate != destination and
             candidate.parent != destination.parent,
             'candidate is not a private staged regular file')
        actual_files = {str(path): sha(Path(path)) for path in files}
        need(list(actual_files.values()) == expected_validation_hashes,
             'prepared validation source bytes/order differ from positive job')
        observed['candidate_sha256_before_syntax'] = sha(candidate)
        need(observed['candidate_sha256_before_syntax'] == sha(overlay),
             'staged candidate differs from selected overlay before mutation')
        with candidate.open('a', encoding='utf-8') as stream:
            stream.write('\n' + SENTINEL + '\n')
        observed['candidate_sha256_with_syntax_error'] = sha(candidate)
        observed['validation_source_sha256'] = actual_files
        observed['include_flags'] = list(flags)
        observed['extra_flags'] = list(kwargs.get('extra_flags') or ())
        observed['candidate_private'] = True
        try:
            return real_simulate(cpu_name, files, flags, candidate_dir, **kwargs)
        except subprocess.CalledProcessError as exc:
            observed['compiler_command'] = exc.cmd
            observed['compiler_stdout_tail'] = str(exc.output or '')[-2000:]
            observed['compiler_stderr_tail'] = str(exc.stderr or '')[-4000:]
            raise

    before_dest = sha(destination)
    started = time.monotonic()
    with mock.patch.object(main, 'BUILD_DIR', str(build)), \
            mock.patch.object(hdl_process, 'BUILD_DIR', str(build)), \
            mock.patch.object(main, 'simulate_to_check', side_effect=run_real_compiler):
        try:
            main.build_wrapper(str(config_dir), destination.stem, 0, 'unused',
                               str(source), str(destination.parent), False, False,
                               **({'sv_overlay': str(overlay)} if profile == 'ibex' else
                                  {'vhdl_overlay': str(overlay),
                                   'f03x_checked_binding': True,
                                   'ghdl_omit_verilator_latches': True,
                                   'ghdl_pipelined_wishbone_generic': True}))
        except subprocess.CalledProcessError as exc:
            observed['failure_type'] = type(exc).__name__
        else:
            raise AssertionError('deliberately invalid staged candidate promoted')
    observed['elapsed_seconds'] = time.monotonic() - started
    observed['cumulative_child_ru_maxrss_kib'] = resource.getrusage(
        resource.RUSAGE_CHILDREN).ru_maxrss
    observed['destination_sha256_before'] = before_dest
    observed['destination_sha256_after'] = sha(destination)
    observed['staging_remaining'] = sorted(
        item.name for item in destination.parent.parent.glob('.wrapper-candidate-*'))
    need(observed['invocations'] == 1 and observed['failure_type'] == 'CalledProcessError',
         'real compiler did not fail once at validation')
    need(SENTINEL in (observed['compiler_stderr_tail'] + observed['compiler_stdout_tail']) and
         observed['destination_sha256_after'] == before_dest and
         not observed['staging_remaining'],
         'compile failure did not preserve destination or identify sentinel')
    return observed


def run_ibex(temp: Path) -> dict:
    old, saved, pins = repeat.preflight()
    selected = saved['selected_compile_sources']
    before = canonical_snapshot('ibex', selected)
    need(before['config'] == old['before']['config_sha256'] and
         before['overlay'] == old['before']['wrapper_sha256'],
         'Ibex canonical source pins changed')
    destination = temp / 'ibex-output' / 'ibex.sv'
    destination.parent.mkdir()
    shutil.copyfile(repeat.IBEX_WRAPPER, destination)
    repeat.IBEX_WRAPPER = destination
    positive_gate = gate()
    known_good = repeat.run_ibex(1, saved, pins)
    positive = known_good['result']
    need(positive['status'] == 'pass' and positive['signature_found'] is True and
         known_good['input_snapshot_equal'] is True and
         sha(destination) == before['overlay'], 'Ibex destination did not validate')
    expected_hashes = [sha(repeat.IBEX_SOURCE / name) for name in selected]
    failure_gate = gate()
    failure = private_compile_failure(
        profile='ibex', destination=destination, source=repeat.IBEX_SOURCE,
        config_dir=repeat.IBEX_CONFIG.parent, overlay=RV / 'overlay/ibex/wrappers/ibex.sv',
        expected_validation_hashes=expected_hashes, temp=temp)
    after = canonical_snapshot('ibex', selected)
    need(after == before, 'Ibex canonical config/source/overlay/image changed')
    return {'profile': 'ibex_sv', 'canonical_before': before, 'canonical_after': after,
            'positive_gate': positive_gate, 'positive': {
                'argv': known_good['argv'], 'status': positive['status'],
                'stage': positive['stage'], 'signature_found': positive['signature_found'],
                'smoke_only': positive['smoke_only'], 'destination_sha256': sha(destination),
                'normalized_result_sha256': known_good['normalized_result_sha256'],
                'elapsed_seconds': known_good['elapsed_seconds']},
            'failure_gate': failure_gate, 'failure': failure}


def run_f03x(temp: Path, module) -> dict:
    selected = module.selected_order()
    before = canonical_snapshot('f03x', selected)
    source = temp / 'f03x-private-source'
    shutil.copytree(module.SOURCE, source, symlinks=True)
    cfg = temp / 'private-config' / 'cores'
    cfg.mkdir(parents=True)
    shutil.copyfile(module.CONFIG, cfg / 'F03x.json')
    patch_link = temp / 'private-config' / 'comments' / json.loads(module.CONFIG.read_text())['patch']
    patch_link.parent.mkdir(parents=True)
    patch_link.symlink_to(module.PATCH)
    destination = temp / 'f03x-output' / 'F03x.vhd'
    destination.parent.mkdir()
    shutil.copyfile(module.OVERLAY, destination)
    positive_gate = gate()
    config_data = json.loads((cfg / 'F03x.json').read_text())
    with main.temporary_config_patch(config_data, cfg, source):
        patched = {str(source / name): sha(source / name) for name in selected}
        argv = module.build_validation_argv(source)
        argv[argv.index('--wrapper-path') + 1] = str(destination)
        argv.extend(('--validate-wrapper-sha256', sha(destination),
                     '--validate-memory-sha256', sha(module.MEMORY)))
        for name in selected:
            argv.extend(('--validate-rtl-sha256', patched[str(source / name)]))
        caller = temp / 'f03x-positive-caller'
        caller.mkdir()
        started = time.monotonic()
        invocation = module.bounded(argv, cwd=caller, timeout=module.CLI_TIMEOUT_SECONDS)
        elapsed = time.monotonic() - started
        need(not invocation['timed_out'] and invocation['returncode'] == 0,
             'F03x known-good public CLI did not complete')
        positive = json.loads(invocation['stdout'])
        need(positive['status'] == 'pass' and positive['signature_found'] is True and
             positive['smoke_only'] is True and sha(destination) == before['overlay'],
             'F03x known-good destination did not validate')
    need({name: sha(source / name) for name in selected} == module.pinned_sources(),
         'F03x disposable patch was not restored')
    # The public generator prepares a fresh private copy from canonical inputs;
    # its callback receives the exact same patched source bytes as above.
    failure_gate = gate()
    # Callback paths differ between private roots, so compare in selected order.
    expected_patched = [patched[str(source / name)] for name in selected]
    failure = private_compile_failure(
        profile='f03x', destination=destination, source=module.SOURCE,
        config_dir=module.CONFIG.parent, overlay=module.OVERLAY,
        expected_validation_hashes=expected_patched, temp=temp)
    after = canonical_snapshot('f03x', selected)
    need(after == before, 'F03x canonical config/source/overlay/patch/image changed')
    return {'profile': 'f03x_vhdl', 'canonical_before': before, 'canonical_after': after,
            'positive_gate': positive_gate, 'positive': {
                'argv': argv, 'status': positive['status'], 'stage': positive['stage'],
                'signature_found': positive['signature_found'],
                'smoke_only': positive['smoke_only'],
                'destination_sha256': sha(destination),
                'elapsed_seconds': elapsed},
            'failure_gate': failure_gate, 'failure': failure}


def main_cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=REPORT)
    parser.add_argument('--preflight-only', action='store_true')
    parser.add_argument('--retry-f03x', action='store_true',
                        help='Preserve the first SV receipt and rerun only the corrected F03x pair')
    args = parser.parse_args()
    repeat.preflight()
    module = load_f03x()
    if args.preflight_only:
        return
    if args.report.exists() and not args.retry_f03x:
        raise FileExistsError(f'Preserved one-attempt receipt exists: {args.report}')
    record = {'schema': 'p0c-real-compiler-failure-preservation/v1',
              'foundation': subprocess.check_output(
                  ['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip(),
              'rv_bench_revision': module.RV_BENCH_REVISION,
              'meaning': 'real compiler failure after private staged syntax mutation; canonical inputs untouched',
              'runs': [], 'failure': None}
    if args.retry_f03x:
        record = json.loads(args.report.read_bytes())
        need(len(record['runs']) == 1 and record['runs'][0]['profile'] == 'ibex_sv',
             'F03x retry requires saved single SV receipt')
        record['earlier_attempts'] = [{
            'profile': 'f03x_vhdl',
            'outcome': 'harness option error before syntax sentinel',
            'first_compiler_mismatch': "ghdl:error: unknown command option '--latches'",
            'runner_failure': record['failure'],
        }]
        record['failure'] = None
    try:
        with tempfile.TemporaryDirectory(prefix='p0c-real-compiler-failure-') as dirname:
            temp = Path(dirname)
            if not args.retry_f03x:
                record['runs'].append(run_ibex(temp))
                args.report.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')
            record['runs'].append(run_f03x(temp, module))
    except Exception as exc:
        record['failure'] = f'{type(exc).__name__}: {exc}'
        raise
    finally:
        args.report.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main_cli()
