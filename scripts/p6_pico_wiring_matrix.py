"""Requalify one pinned PicoRV32 job and two wiring mutants under one profile.

The historical P1C receipts remain immutable. This matrix reuses their directed
oracle with the current, explicitly pinned Wrapper validator source.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from scripts import p1c_pico_alu_raw_qualify as base
from scripts import p1c_pico_subword_small_qualify as subword


ROOT = Path(__file__).resolve().parents[1]
SOURCE_REVISION = '87c89acc18994c8cf9a2311e871818e87d304568'
CURRENT_PINS = {
    'core/hdl_process.py': '56d842a568ef4e25c23e14b260d2698366c11535e718d736e08abd5b19177cbc',
    'core/validation/wishbone_response_monitor.py': 'ff67afdf1a9d175c0b92bae2a3353584fab78c1a8d1e59f73adcbd3f73722d6b',
    'internal/axi4_to_wishbone.sv': 'c882acb3ef8e5d0188de4fc14c2272b6c3b3d315f0447317f014988e0c5d1fdc',
    'internal/axi4lite_to_wishbone.sv': 'f239f2b687ba6e43b3d58a0581521e62a6bef857c34bd8d9ba0ebd6fcc837cca',
    'internal/ahblite_to_wishbone.sv': 'a4a642e3ab0aa94f13ebdd135855ffa0d98cd96ba46f2096e61f1144b02c2561',
    'scripts/p1c_pico_alu_raw_qualify.py': '64bcd65082d4ed5c2a56d7f59710b56934f30ab3489cabf9426b44e4fa23cfb5',
    'scripts/p1c_pico_subword_small_qualify.py': '805d5b0143867c8f4886476b85637f7b211a1070260ee966019e9f4e95283cca',
}
CANDIDATES = (
    ('good', 'p1b_picorv32_native_single.sv',
     '64845ec8e98e9a7415bdcf3bfc704c04dfc6d8addecd46a300aee2d098b2b65f', None),
    ('mask', 'p1c_pico_mutant_mask.sv',
     '371488eef3b8ca4dde737d7a4a6b0ae9abc3330063a4b2158caf643bf97250bf',
     ('data_events', 1)),
    ('read', 'p1c_pico_mutant_read.sv',
     '58db335b499b63629632b55abd94fcd0343b938fcdf4427e222a1ab270d59216',
     ('data_events', 10)),
)


def _sha(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Pinned input is not a regular file: {path}')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _preflight() -> dict[str, str]:
    if base.SOURCE_PINS['core/hdl_process.py'] == CURRENT_PINS['core/hdl_process.py']:
        raise ValueError('Historical validator pin unexpectedly changed')
    pins = dict(base.SOURCE_PINS)
    pins.pop('core/wishbone_response_monitor.py')  # historical path is now a compatibility symlink
    pins.update(CURRENT_PINS)
    for name, expected in pins.items():
        path = Path(name) if name.startswith('/') else ROOT / name
        if _sha(path) != expected:
            raise ValueError(f'Pinned input changed: {name}')
    for _, filename, digest, _ in CANDIDATES:
        if _sha(ROOT / 'tests/fixtures' / filename) != digest:
            raise ValueError(f'Pinned candidate changed: {filename}')
    revision = subprocess.run(
        ['git', '-C', str(base.CORE.parent), 'rev-parse', 'HEAD'],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    if revision != SOURCE_REVISION:
        raise ValueError('PicoRV32 source revision changed')
    return pins


def _normalized_calls(result: dict) -> list[dict]:
    root = result['run_root']
    replacements = ((root, '{RUN_ROOT}'), (str(ROOT), '{WRAPPER_ROOT}'),
                    (str(base.CORE.parent), '{CORE_ROOT}'))
    def normalize(value: str) -> str:
        for source, label in replacements:
            value = value.replace(source, label)
        return value
    return [{
        'argv': [normalize(token) for token in call['argv']],
        'cwd': normalize(call['cwd']),
        'timeout': call['timeout'],
    } for call in result['calls']]


def run_matrix(run_root: Path) -> dict:
    """Run the exact good/mask/read matrix in serial, retaining raw job files."""
    if run_root.exists():
        raise ValueError('Run root already exists')
    pins = _preflight()
    run_root.mkdir(parents=True)
    previous = base.SOURCE_PINS
    base.SOURCE_PINS = dict(pins)
    try:
        results = {}
        for name, filename, digest, _ in CANDIDATES:
            candidate = ROOT / 'tests/fixtures' / filename
            results[name] = subword.qualify(candidate, digest, run_root / name)
    finally:
        base.SOURCE_PINS = previous

    good_calls = _normalized_calls(results['good'])
    generated = {}
    for name, _, _, mismatch in CANDIDATES:
        result = results[name]
        if len(result.get('calls', ())) != 2 or any(
                call['returncode'] != 0 for call in result['calls']):
            raise RuntimeError(f'{name}: compile/run did not complete')
        if _normalized_calls(result) != good_calls:
            raise RuntimeError(f'{name}: effective job differs from control')
        if result.get('smoke_result') != {'status': 'pass', 'smoke_only': True,
                                           'stage': 'runtime'}:
            raise RuntimeError(f'{name}: legacy signature smoke differs')
        if result.get('accepted_count') != result.get('completion_count'):
            raise RuntimeError(f'{name}: accepted/completed transaction counts differ')
        generated[name] = {
            file: _sha(run_root / name / 'build' / file)
            for file in ('verification_top.sv', 'memory.sv')
        }
        if generated[name] != generated['good']:
            raise RuntimeError(f'{name}: generated verification harness differs')
        actual = result.get('first_mismatch')
        if mismatch is None:
            if result.get('status') != 'directed' or actual is not None:
                raise RuntimeError('known-good directed job failed')
        elif (result.get('status') != 'failed' or not isinstance(actual, dict)
              or (actual.get('path'), actual.get('index')) != mismatch):
            raise RuntimeError(f'{name}: directed oracle did not detect pinned wiring fault')

    portable_pins = {
        ('core:picorv32.v' if name == str(base.CORE) else
         'core_config:picorv32.json' if name == str(base.CONFIG) else
         'tool:verilator' if name == '/usr/bin/verilator' else name): digest
        for name, digest in pins.items()
    }
    key = {
        'schema': 'wrapper-phase6-pico-job/v1',
        'matrix_script_sha256': _sha(Path(__file__)),
        'source_revision': SOURCE_REVISION,
        'selected_pins': portable_pins,
        'candidate_sha256': {name: digest for name, _, digest, _ in CANDIDATES},
        'generated_harness_sha256': generated['good'],
        'profile': 'PicoRV32 Single Wishbone, subword-small, one shared memory',
        'effective_calls': good_calls,
    }
    cache_key = hashlib.sha256(json.dumps(key, sort_keys=True,
                                         separators=(',', ':')).encode()).hexdigest()
    return {'schema': 'wrapper-phase6-wiring-matrix/v1', 'cache_key': cache_key,
            'job': key, 'results': results,
            'detected_mutations': 2, 'total_mutations': 2}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output already exists')
    report = run_matrix(args.run_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write('\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
