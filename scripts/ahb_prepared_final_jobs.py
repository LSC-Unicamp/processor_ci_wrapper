"""Capture new prepared AHB SV/VHDL jobs and a paired VHDL response oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
from core import ahb_single_staged_validation as staged  # noqa: E402


BENCH = ROOT / 'tests/fixtures/p4c_ahb_selected_response_tb.vhd'
PROFILE = 'ahb32-nonseq-single-okay-v1'
PORTS = ('HADDR', 'HTRANS', 'HWRITE', 'HSIZE', 'HBURST', 'HPROT',
         'HMASTLOCK', 'HWDATA', 'HRDATA', 'HREADY', 'HRESP')
EXPECTED = 'A5C31D72'
MUTANT = 'A5C31D73'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def preflight() -> dict:
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    if not available or int(available.group(1)) < 12 * 1024 * 1024:
        raise RuntimeError('P4-C requires 12 GiB MemAvailable')
    if shutil.disk_usage('/tmp').free < 4 * 1024**3:
        raise RuntimeError('P4-C requires 4 GiB free /tmp')
    tools = {}
    for name in ('verilator', 'ghdl'):
        binary = shutil.which(name)
        if binary is None:
            raise RuntimeError(f'Missing HDL tool: {name}')
        version = subprocess.run([binary, '--version'], capture_output=True,
                                 text=True, check=True).stdout.splitlines()[0]
        tools[name] = {'binary': binary, 'binary_sha256': sha(Path(binary)),
                       'version': version}
    for is_vhdl in (False, True):
        suffix = 'vhd' if is_vhdl else 'sv'
        pins = staged._PINS[is_vhdl]
        for path, expected in (
            (ROOT / f'core/fixtures/ahb_single_staged_core.{suffix}', pins['source']),
            (ROOT / f'core/fixtures/ahb_single_staged_tb.{suffix}', pins['bench']),
            (ROOT / f'internal/ahblite_to_wishbone.{suffix}', pins['adapter']),
        ):
            if sha(path) != expected:
                raise RuntimeError(f'Selected AHB source pin changed: {path}')
    return tools


def normalize(value: str, roots: dict[str, Path]) -> str:
    for label, path in sorted(roots.items(), key=lambda item: len(str(item[1])), reverse=True):
        value = value.replace(str(path), '{' + label + '}')
    return value


def run_command(argv: list[str], cwd: Path, timeout: int) -> dict:
    result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return {'argv': argv, 'cwd': str(cwd), 'returncode': result.returncode,
            'stdout': result.stdout, 'stderr': result.stderr}


def response_events(output: str) -> dict:
    accepts = re.findall(r'P4C_ACCEPT sample=([1-9]) addr=([0-9A-F]{8})', output)
    words = re.findall(r'P4C_RESPONSE value=([0-9A-F]{8})', output)
    if accepts != [('1', '00001040'), ('2', '00001040'), ('3', '00001040')]:
        raise RuntimeError(f'P4-C accepted-event schedule changed: {accepts}')
    if len(words) != 1:
        raise RuntimeError(f'P4-C response event count changed: {words}')
    # These are three held-request samples, not three accepted transactions.
    return {'request_samples': [{'sample': int(sample), 'addr': addr}
                                for sample, addr in accepts],
            'response': {'role': 'core', 'write': False, 'addr': '00001040',
                         'value': words[0]}}


def paired_response_job(candidate: Path, source: Path, adapter: Path,
                        pair_root: Path) -> dict:
    pair_root.mkdir(parents=True)
    ghdl = shutil.which('ghdl')
    assert ghdl is not None
    inputs = (adapter, source, candidate, BENCH)
    before = {str(path): sha(path) for path in inputs}
    commands = [
        [ghdl, '-a', '--std=08', f'--workdir={pair_root}', *(str(path) for path in inputs)],
        [ghdl, '-e', '--std=08', f'--workdir={pair_root}', 'tb'],
    ]
    stages = [run_command(argv, pair_root, 30) for argv in commands]
    if any(stage['returncode'] != 0 for stage in stages):
        raise RuntimeError('P4-C paired VHDL compile/elaboration failed: '
                           + str(stages)[-1200:])
    variants = []
    for corrupt, expected_word in ((False, EXPECTED), (True, MUTANT)):
        argv = [ghdl, '-r', '--std=08', f'--workdir={pair_root}', 'tb',
                f'-gCORRUPT={str(corrupt).lower()}', '--assert-level=error',
                '--stop-time=220ns']
        stage = run_command(argv, pair_root, 30)
        output = stage['stdout'] + stage['stderr']
        events = response_events(output)
        if events['response']['value'] != expected_word:
            raise RuntimeError('P4-C response value changed')
        if corrupt:
            if (stage['returncode'] == 0 or 'AHB read response mismatch' not in output or
                    'P4C_RESPONSE_PAIR_POSITIVE_PASS' in output):
                raise RuntimeError('P4-C negative response failed to reject')
        elif (stage['returncode'] != 0 or
              output.count('AHB_PUBLIC_VHDL_CORE_COMPLETED') != 1 or
              output.count('P4C_RESPONSE_PAIR_POSITIVE_PASS') != 1):
            raise RuntimeError('P4-C positive response did not complete')
        after = {str(path): sha(path) for path in inputs}
        if before != after:
            raise RuntimeError('P4-C pair input changed during execution')
        variants.append({'corrupt': corrupt, 'stage': stage, 'events': events,
                         'input_sha256_before': before, 'input_sha256_after': after,
                         'first_mismatch': None if not corrupt else {
                             'event': 0, 'field': 'value', 'expected': EXPECTED,
                             'observed': MUTANT}})
    if variants[0]['events']['request_samples'] != variants[1]['events']['request_samples']:
        raise RuntimeError('P4-C pair held-request sample identity changed')
    return {'boundary': 'independent response harness on the public staged candidate',
            'compile_stages': stages, 'variants': variants,
            'ordered_compile_inputs': [str(path) for path in inputs],
            'compile_input_sha256': before}


def run_case(scratch: Path, is_vhdl: bool) -> dict:
    suffix = 'vhd' if is_vhdl else 'sv'
    language = 'vhdl' if is_vhdl else 'sv'
    case_root = scratch / language
    source_dir = case_root / 'source'
    config_dir = case_root / 'config'
    output_dir = case_root / 'output'
    for directory in (source_dir, config_dir, output_dir):
        directory.mkdir(parents=True)
    source = source_dir / f'core.{suffix}'
    source.write_bytes((ROOT / f'core/fixtures/ahb_single_staged_core.{suffix}').read_bytes())
    config = config_dir / 'fixture.json'
    config.write_text(json.dumps({
        'files': [source.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AHB', 'memory_interface': 'Single',
                      'ahb_single_opt_in': True, 'ahb_capability_profile': PROFILE},
        'connections': {name: name for name in PORTS},
    }))
    adapter = ROOT / f'internal/ahblite_to_wishbone.{suffix}'
    pins = staged._PINS[is_vhdl]
    original_run = staged._run
    original_validate = staged.validate_staged_ahb_single
    executed = []
    selected = {}

    def capture(argv: list[str], *, cwd: Path, timeout: int):
        result = original_run(argv, cwd=cwd, timeout=timeout)
        executed.append({'argv': argv[5:], 'cwd': str(cwd),
                         'returncode': result.returncode,
                         'stdout_tail': result.stdout[-1000:],
                         'stderr_tail': result.stderr[-1000:]})
        return result

    def validate(candidate: Path, validation_root: Path, **kwargs):
        selected['candidate_path'] = str(candidate)
        selected['validation_root'] = str(validation_root)
        selected['candidate_sha256_before'] = sha(candidate)
        result = original_validate(candidate, validation_root, **kwargs)
        selected['public_validator_status'] = result['status']
        selected['public_validator_result'] = result['result']
        if is_vhdl:
            selected['pair'] = paired_response_job(
                candidate, source, adapter, case_root / 'pair')
        selected['candidate_sha256_after'] = sha(candidate)
        return result

    initial = {'source': sha(source), 'config': sha(config), 'adapter': sha(adapter)}
    with mock.patch.object(staged, '_run', side_effect=capture), \
            mock.patch.object(staged, 'validate_staged_ahb_single', side_effect=validate):
        main.build_wrapper(str(config_dir), 'fixture', 10, 'unused',
                           str(source_dir), str(output_dir), False, False,
                           selected_adapter_validate=True)
    final = {'source': sha(source), 'config': sha(config), 'adapter': sha(adapter)}
    if initial != final:
        raise RuntimeError('P4-C canonical input changed during public build')
    wrapper = output_dir / f'fixture.{suffix}'
    if (sha(wrapper) != selected['candidate_sha256_before'] or
            sha(wrapper) != selected['candidate_sha256_after'] or
            sha(wrapper) != pins['candidate']):
        raise RuntimeError('P4-C promoted wrapper differs from staged candidate')
    stage_dir = Path(selected['candidate_path']).parent
    roots = {'WRAPPER_ROOT': ROOT, 'CASE_ROOT': case_root,
             'SOURCE_ROOT': source_dir, 'CONFIG_ROOT': config_dir,
             'OUTPUT_ROOT': output_dir, 'STAGE_DIR': stage_dir,
             'VALIDATION_ROOT': Path(selected['validation_root']),
             'PAIR_ROOT': case_root / 'pair'}

    def normalized_stage(stage: dict) -> dict:
        return {key: ([normalize(str(token), roots) for token in value]
                      if key == 'argv' else normalize(value, roots)
                      if key in ('cwd', 'stdout_tail', 'stderr_tail') else value)
                for key, value in stage.items()}

    pair = selected.get('pair')
    if pair:
        pair['ordered_compile_inputs'] = [normalize(p, roots) for p in pair['ordered_compile_inputs']]
        pair['compile_input_sha256'] = {normalize(p, roots): h
                                        for p, h in pair['compile_input_sha256'].items()}
        pair['compile_stages'] = [normalized_stage(s) for s in pair['compile_stages']]
        for variant in pair['variants']:
            variant['stage'] = normalized_stage(variant['stage'])
            for field in ('input_sha256_before', 'input_sha256_after'):
                variant[field] = {normalize(p, roots): h for p, h in variant[field].items()}
    return {
        'language': language, 'selected_profile': PROFILE,
        'binding': {'core_top': 'fixture_core', 'connections': {name: name for name in PORTS},
                    'adapter_generics': ['HOLD_SINGLE_REQUEST', 'REQUIRE_VALID_HTRANS',
                                         'SINGLE_ONLY_RUNTIME_GUARD']},
        'canonical_input_sha256_before': initial,
        'canonical_input_sha256_after': final,
        'wrapper_sha256': sha(wrapper),
        'public_validator': {'status': selected['public_validator_status'],
                             'result': selected['public_validator_result'],
                             'stages': [normalized_stage(stage) for stage in executed]},
        'response_pair': pair,
        'path_normalization': {key: str(value) for key, value in roots.items()},
    }


def materialize_effective_jobs(report: dict) -> dict:
    """Attach explicit final-job manifests to an already executed receipt."""
    for case in report['cases']:
        is_vhdl = case['language'] == 'vhdl'
        suffix = 'vhd' if is_vhdl else 'sv'
        bench = f'{{WRAPPER_ROOT}}/core/fixtures/ahb_single_staged_tb.{suffix}'
        adapter = f'{{WRAPPER_ROOT}}/internal/ahblite_to_wishbone.{suffix}'
        source = f'{{SOURCE_ROOT}}/core.{suffix}'
        wrapper = f'{{STAGE_DIR}}/fixture.{suffix}'
        digests = case['canonical_input_sha256_before']
        lookup = {bench: staged._PINS[is_vhdl]['bench'], adapter: digests['adapter'],
                  source: digests['source'], wrapper: case['wrapper_sha256']}
        compile_argv = case['public_validator']['stages'][0]['argv']
        ordered = compile_argv[-4:]
        if set(ordered) != set(lookup):
            raise RuntimeError('P4-C ordered public compile inputs changed')
        case['effective_job'] = {
            'schema': 'wrapper-effective-job/v1',
            'boundary': 'public main.build_wrapper prepared selected family validation',
            'ordered_compile_inputs': [
                {'path': path, 'sha256': lookup[path],
                 'library': 'work' if is_vhdl else None}
                for path in ordered],
            'tool': report['tools']['ghdl' if is_vhdl else 'verilator'],
            'wrapper_sha256': case['wrapper_sha256'],
            'config_sha256': digests['config'],
            'typed_connections': case['binding']['connections'],
            'adapter_generics': {
                'HOLD_SINGLE_REQUEST': True,
                'REQUIRE_VALID_HTRANS': True,
                'SINGLE_ONLY_RUNTIME_GUARD': True,
            },
            'flags_and_macros': (['--std=08', '--assert-level=error', '--stop-time=220ns']
                                 if is_vhdl else
                                 ['--binary', '--timing', '--Wno-fatal', '-j', '1', '-DSIMULATION']),
            'memory_images': [],
            'memory_response_source': 'independent bundled fixture sink',
            'stages': case['public_validator']['stages'],
            'result': case['public_validator']['result'],
        }
    return report


def main_cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scratch-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    scratch = args.scratch_root.resolve()
    if scratch.exists():
        raise ValueError(f'Fresh isolated scratch root required: {scratch}')
    tools = preflight()
    scratch.mkdir(parents=True)
    cases = [run_case(scratch, language) for language in (False, True)]
    report = {'schema': 'wrapper-p4c-new-prepared-jobs/v1',
              'foundation': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                                           capture_output=True, text=True, check=True).stdout.strip(),
              'evidence_boundary': 'new public prepared AHB Single staged final jobs',
              'tools': tools, 'cases': cases,
              'frozen_comparison': {
                  'reference': 'docs/legacy-wrapper-effective-input-baseline.json',
                  'capture_only': True, 'same_core_config': False,
                  'historical_final_job_equality': 'unavailable',
                  'classification': 'new selected synthetic AHB profile absent from frozen five-case API capture',
              }}
    materialize_effective_jobs(report)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print('SV public stages', [x['returncode'] for x in cases[0]['public_validator']['stages']])
    print('VHDL public stages', [x['returncode'] for x in cases[1]['public_validator']['stages']])
    print('VHDL pair', [x['stage']['returncode'] for x in cases[1]['response_pair']['variants']])


if __name__ == '__main__':
    main_cli()
