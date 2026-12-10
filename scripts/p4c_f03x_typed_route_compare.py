"""Compare the two current, opt-in F03x public final GHDL jobs.

This records executed validator commands; it does not reconstruct them from
the implementation. Run once to produce the checked-in evidence JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
RV = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
sys.path.insert(0, str(ROOT))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(value: str, private: Path, build: Path) -> str:
    value = value.replace(str(build), '{BUILD_DIR}')
    value = re.sub(r'/var/tmp/wrapper-source-[^/\s]+/source', '{SOURCE_ROOT}', value)
    value = re.sub(re.escape(str(private)) + r'/\.wrapper-candidate-[^/\s]+',
                   '{OUTPUT_DIR}', value)
    return value.replace(str(private / 'output'), '{OUTPUT_DIR}')


def classify(path: str) -> str:
    if path.startswith('calls'):
        return 'executed_ghdl_argv_or_result'
    if path.startswith('selected_sources') or path.startswith('source_libraries'):
        return 'prepared_source_selection'
    if path.startswith('generic') or path.startswith('harness_generic'):
        return 'effective_wrapper_generic'
    if path.startswith('flags'):
        return 'effective_frontend_flags'
    if path.startswith('wrapper_sha256') or path.startswith('artifact'):
        return 'wrapper_artifact'
    if path.startswith('validator') or path.startswith('exception'):
        return 'validator_outcome'
    return 'other_recorded_difference'


def differences(left: object, right: object, prefix: str = '') -> list[dict]:
    if isinstance(left, dict) and isinstance(right, dict):
        keys = sorted(set(left) | set(right))
        return [d for key in keys for d in differences(left.get(key, '<absent>'),
                                                          right.get(key, '<absent>'),
                                                          f'{prefix}.{key}' if prefix else key)]
    if isinstance(left, list) and isinstance(right, list):
        if left == right:
            return []
        return [{'path': prefix, 'classification': classify(prefix),
                 'interim': left, 'typed': right}]
    if left == right:
        return []
    return [{'path': prefix, 'classification': classify(prefix),
             'interim': left, 'typed': right}]


def run_case(name: str, private: Path, config: Path, source: Path,
             overlay: Path, manifest: Path) -> dict:
    import main
    from core import hdl_process

    private.mkdir(exist_ok=True)
    output = private / 'output'
    build = private / 'build'
    calls: list[dict] = []
    seen: dict = {}
    prepared: dict = {}
    real_capture = hdl_process._run_capture
    real_validate = hdl_process.validate_wrapper_simulation
    real_simulate = main.simulate_to_check
    start = time.monotonic()

    def capture(command, cwd, env=None, timeout=None):
        remaining = max(1, int(120 - (time.monotonic() - start)))
        result = real_capture(command, cwd, env=env, timeout=min(timeout or remaining, remaining))
        calls.append({'argv': [normalize(str(t), private, build) for t in command],
                      'cwd': normalize(str(cwd), private, build),
                      'returncode': result.returncode,
                      'stdout_tail': normalize(result.stdout or '', private, build)[-500:],
                      'stderr_tail': normalize(result.stderr or '', private, build)[-500:]})
        return result

    def validate(*args, **kwargs):
        result = real_validate(*args, **kwargs)
        seen.update({key: result.get(key) for key in
                     ('status', 'stage', 'signature_found', 'smoke_only')})
        seen['reason_tail'] = normalize(str(result.get('reason', '')), private, build)[-500:]
        return result

    def simulate(*args, **kwargs):
        prepared.update({
            'selected_sources': [normalize(str(p), private, build) for p in args[1]],
            'source_libraries': kwargs.get('vhdl_source_libraries'),
            'work_library': kwargs.get('vhdl_work_library'),
            'vhdl_standard': kwargs.get('vhdl_standard'),
            'flags': kwargs.get('extra_flags'),
            'generic': kwargs.get('vhdl_generics'),
            'generic_types': {key: type(value).__name__ for key, value in
                              (kwargs.get('vhdl_generics') or {}).items()},
        })
        return real_simulate(*args, **kwargs)

    def alarm_handler(_signum, _frame):
        raise TimeoutError('public build_wrapper job exceeded 120 seconds')

    previous = signal.signal(signal.SIGALRM, alarm_handler)
    signal.alarm(120)
    logging.disable(logging.CRITICAL)
    try:
        with mock.patch.object(main, 'BUILD_DIR', build), \
             mock.patch.object(hdl_process, 'BUILD_DIR', build), \
             mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
             mock.patch.object(hdl_process, 'validate_wrapper_simulation', side_effect=validate), \
             mock.patch.object(main, 'simulate_to_check', side_effect=simulate):
            try:
                options = {'f03x_checked_binding': True,
                           'ghdl_pipelined_wishbone_generic': True} if name == 'interim' else {
                               'typed_vhdl_binding': str(manifest),
                               'neutral_core_config': str(private / 'f03x_shadow.json')}
                main.build_wrapper(
                    config=str(config), processor='F03x', context=10, model='unused',
                    processor_path=str(source), output=str(output), convert=False,
                    format=False, vhdl_overlay=str(overlay),
                    ghdl_omit_verilator_latches=True, **options)
                exception = None
            except Exception as exc:
                exception = {'type': type(exc).__name__,
                             'message': normalize(str(exc), private, build)[-500:]}
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
        logging.disable(logging.NOTSET)

    artifact = output / 'F03x.vhd'
    harness = build / 'verification_top.vhd'
    return {**prepared,
            'route_controls': ({'f03x_checked_binding': True,
                                'ghdl_omit_verilator_latches': True,
                                'ghdl_pipelined_wishbone_generic': True}
                               if name == 'interim' else
                               {'typed_vhdl_binding': 'pinned manifest',
                                'neutral_core_config': 'authored 1.2 shadow',
                                'ghdl_omit_verilator_latches': True}),
            'calls': calls, 'validator': seen or None,
            'exception': exception, 'artifact': artifact.exists(),
            'wrapper_sha256': sha(artifact) if artifact.exists() else None,
            'harness_generic': bool(harness.exists() and
                                    re.search(r'PIPELINED_WISHBONE\s*=>\s*true',
                                              harness.read_text(), re.I)),
            'duration_seconds': round(time.monotonic() - start, 3)}


def main_cli() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    import main
    from core.typed_vhdl_binding_manifest import load_typed_vhdl_binding_manifest

    config = RV / 'config/cores/F03x.json'
    source = RV / 'cores/F03x'
    patch = RV / 'overlay/_repos/F03x/patches/F03x.patch'
    overlay = RV / 'overlay/F03x/wrappers/F03x.vhd'
    manifest = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'
    flat = json.loads(config.read_text())
    typed = load_typed_vhdl_binding_manifest(manifest)
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=source,
                              check=True, capture_output=True, text=True).stdout.strip()
    expected = {'config': '35a38a22094b2b1afae40c0203d4d2bb8cdce721ffe8f63e416e5163f8ec436f',
                'patch': '4298791209a68b4aa4b2287d4b37c827a44eb690cfcdd4b2d833736c643f52cf',
                'overlay': 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575',
                'revision': 'c8d82f8b97530aabd5bd11cbb5dc4f0a9dee8a81'}
    pins = {'config': sha(config), 'patch': sha(patch), 'overlay': sha(overlay),
            'manifest': sha(manifest), 'revision': revision,
            'config_path': str(config), 'patch_path': str(patch),
            'overlay_path': str(overlay), 'source_path': str(source),
            'selected_source_sha256': [
                {'path': item.path, 'sha256': item.sha256}
                for item in typed.identity.selected_sources],
            'wrapper_base': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                          check=True, capture_output=True,
                                          text=True).stdout.strip(),
            'main_py': sha(ROOT / 'main.py'),
            'ghdl': subprocess.run(['ghdl', '--version'], check=True,
                                   capture_output=True, text=True).stdout.splitlines()[0]}
    for key, value in expected.items():
        if pins[key] != value:
            raise ValueError(f'{key} pin drift: {pins[key]} != {value}')
    if len(flat['files']) != 9 or flat['files'] != [s.path for s in typed.identity.selected_sources]:
        raise ValueError('selected source pin drift')
    canonical_before = {str(p): sha(p) for p in (config, patch, overlay, manifest)}
    with tempfile.TemporaryDirectory(prefix='p4c-f03x-compare-') as directory:
        private = Path(directory)
        cases = {}
        for name in ('interim', 'typed'):
            job_dir = private / name
            cfg_dir = job_dir / 'config' / 'cores'
            cfg_dir.mkdir(parents=True)
            shutil.copyfile(config, cfg_dir / 'F03x.json')
            link = cfg_dir.parent / 'comments' / flat['patch']
            link.parent.mkdir(parents=True)
            link.symlink_to(patch)
            if name == 'typed':
                shadow = {'kind': 'core-config', 'schema_version': '1.2.0',
                          'config_key': 'f03x_shadow', 'name': 'F03x shadow',
                          'folder': 'F03x', 'repository': 'https://example.invalid/F03x',
                          'source_revision': revision,
                          'source_sets': {'files': flat['files']},
                          'elaboration': {'top': 'processorci_top'},
                          'integration': {'wrapper': {'vhdl_generics':
                                                      {'PIPELINED_WISHBONE': True}}}}
                (job_dir / 'f03x_shadow.json').write_text(json.dumps(shadow))
                pins['neutral_shadow_sha256'] = sha(job_dir / 'f03x_shadow.json')
                pins['neutral_shadow'] = shadow
            cases[name] = run_case(name, job_dir, cfg_dir, source, overlay, manifest)
            if sha(cfg_dir / 'F03x.json') != pins['config']:
                raise ValueError('private config mutated')
        if {str(p): sha(p) for p in (config, patch, overlay, manifest)} != canonical_before:
            raise ValueError('canonical input mutated')
    comparison_fields = ('selected_sources', 'source_libraries', 'work_library',
                         'vhdl_standard', 'flags', 'generic', 'generic_types',
                         'calls', 'validator', 'exception', 'artifact',
                         'wrapper_sha256', 'harness_generic')
    comparable = {name: {key: case.get(key) for key in comparison_fields}
                  for name, case in cases.items()}
    diffs = differences(comparable['interim'], comparable['typed'])
    successful = all(case['validator'] and case['validator']['status'] == 'pass'
                     and case['artifact'] and not case['exception'] for case in cases.values())
    report = {'kind': 'p4c-f03x-current-typed-route-final-job-compare',
              'scope': 'two accepted current opt-in routes; signature smoke only; no historical CFG-02 or ISA equivalence',
              'limits': {'ghdl_builds': 2, 'serial': True, 'seconds_per_job': 120},
              'pins': pins, 'cases': cases,
              'comparison': {'availability': 'available' if successful else 'unavailable',
                             'equal': not diffs if successful else None,
                             'differences': diffs}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main_cli()
