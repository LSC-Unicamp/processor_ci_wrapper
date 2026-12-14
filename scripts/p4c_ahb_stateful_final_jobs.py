"""Capture current prepared AHB final jobs and same-identity masked-readback pair."""

from __future__ import annotations

import re
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import p4c_ahb_prepared_final_jobs as base


BENCH = base.ROOT / 'tests/fixtures/p4c_ahb_stateful_response_tb.vhd'
EXPECTED = '1122AA44'
MUTANT = '1122AA45'


def response_events(output: str) -> dict:
    accepts = re.findall(r'P4C_ACCEPT role=(write|read) sample=([1-9]) addr=([0-9A-F]{8})', output)
    expected = [('write', '1', '00001040'), ('write', '2', '00001040'),
                ('write', '3', '00001040'), ('read', '1', '00001040'),
                ('read', '2', '00001040')]
    if accepts != expected:
        raise RuntimeError(f'P4-C write/read sample schedule changed: {accepts}')
    words = re.findall(r'P4C_RESPONSE role=read value=([0-9A-F]{8})', output)
    if len(words) != 1:
        raise RuntimeError(f'P4-C response event count changed: {words}')
    return {
        'request_samples': [{'role': role, 'sample': int(sample), 'addr': addr}
                            for role, sample, addr in accepts],
        'response': {'role': 'core', 'write': False, 'addr': '00001040',
                     'value': words[0]},
    }


def paired_response_job(candidate: Path, source: Path, adapter: Path,
                        pair_root: Path) -> dict:
    pair_root.mkdir(parents=True)
    ghdl = shutil.which('ghdl')
    assert ghdl is not None
    inputs = (adapter, source, candidate, BENCH)
    before = {str(path): base.sha(path) for path in inputs}
    commands = [
        [ghdl, '-a', '--std=08', f'--workdir={pair_root}', *(str(path) for path in inputs)],
        [ghdl, '-e', '--std=08', f'--workdir={pair_root}', 'tb'],
    ]
    stages = [base.run_command(argv, pair_root, 30) for argv in commands]
    if any(stage['returncode'] != 0 for stage in stages):
        raise RuntimeError('P4-C paired VHDL compile/elaboration failed: '
                           + str(stages)[-1200:])
    variants = []
    for corrupt, expected_word in ((False, EXPECTED), (True, MUTANT)):
        argv = [ghdl, '-r', '--std=08', f'--workdir={pair_root}', 'tb',
                f'-gCORRUPT={str(corrupt).lower()}', '--assert-level=error',
                '--stop-time=220ns']
        stage = base.run_command(argv, pair_root, 30)
        output = stage['stdout'] + stage['stderr']
        events = response_events(output)
        if events['response']['value'] != expected_word:
            raise RuntimeError('P4-C response value changed')
        if corrupt:
            if (stage['returncode'] == 0 or 'AHB stored readback mismatch' not in output or
                    'P4C_RESPONSE_PAIR_POSITIVE_PASS' in output):
                raise RuntimeError('P4-C negative response failed to reject')
        elif (stage['returncode'] != 0 or
              output.count('AHB_PUBLIC_VHDL_CORE_COMPLETED') != 1 or
              output.count('P4C_RESPONSE_PAIR_POSITIVE_PASS') != 1):
            raise RuntimeError('P4-C positive response did not complete')
        after = {str(path): base.sha(path) for path in inputs}
        if before != after:
            raise RuntimeError('P4-C pair input changed during execution')
        variants.append({'corrupt': corrupt, 'stage': stage, 'events': events,
                         'input_sha256_before': before, 'input_sha256_after': after,
                         'first_mismatch': None if not corrupt else {
                             'event': 0, 'field': 'value', 'expected': EXPECTED,
                             'observed': MUTANT}})
    if variants[0]['events']['request_samples'] != variants[1]['events']['request_samples']:
        raise RuntimeError('P4-C pair write/read sample identity changed')
    return {'boundary': 'independent stateful response harness on the public staged candidate',
            'compile_stages': stages, 'variants': variants,
            'ordered_compile_inputs': [str(path) for path in inputs],
            'compile_input_sha256': before}


def main() -> None:
    # Reuse the executed public preparation/normalization path. Only the
    # independent response harness and its event oracle change at this tip.
    base.BENCH = BENCH
    base.paired_response_job = paired_response_job
    base.main_cli()


if __name__ == '__main__':
    main()
