"""Run one fresh selected PicoRV32 Single ALU/RAW candidate qualification.

This opt-in route reports a directed result only from completed bus responses,
independent program values, final readback and a terminal GPR snapshot. The
legacy signature remains smoke evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import resource
import shutil
import sys
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted


BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
CORE = BENCH / 'cores/picorv32/picorv32.v'
CONFIG = BENCH / 'config/cores/picorv32.json'
IMAGE = ROOT / 'tests/fixtures/p1c_pico_alu_raw.hex'
SIGNED_IMAGE = ROOT / 'tests/fixtures/p1c_pico_alu_raw_signed.hex'
SOURCE_PINS = {
    'core/hdl_process.py': '475dfaac3201f10cfbff9021fab30137bed85f563101e875bea5735d1aee8ae8',
    'core/wishbone_response_monitor.py': 'ff67afdf1a9d175c0b92bae2a3353584fab78c1a8d1e59f73adcbd3f73722d6b',
    'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
    'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
    'internal/soc_main.cpp': '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d',
    'tests/fixtures/p1c_pico_alu_raw.hex': 'ed3ab06a4a3cf12a8a442d71a036e5c71d563c1a786a0bb9a4793ca1fcae5da4',
    str(CORE): '0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622',
    str(CONFIG): '5d1ebde8a445dccafb619c42a8c10780b9bbcf96d79c13728da13091216d50d1',
    '/usr/bin/verilator': 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}
REGISTERS = (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16)
EXPECTED_GPRS = (18, 11, 44, 22, 22, 25, 15, 2, 18, 18, 36, 36, 25)
EXPECTED_DATA = ((True, 0x100, 18), (False, 0x100, 18), (False, 0x100, 18),
                 (True, 0x104, 36), (False, 0x104, 36),
                 (True, 0xFC, 25), (False, 0xFC, 25), (True, 0x3C, 5))
EXPECTED_ACCEPTED = 70
EXPECTED_FIXED2_ACCEPTED = 50
WAIT_PROFILES = ('immediate', 'fixed1', 'fixed2', 'fixed5', 'seed2', 'seed23')
FIXED2_FLAG = '-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=2'
WAIT_FLAGS = {
    'immediate': (),
    'fixed1': ('-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=1',),
    'fixed2': (FIXED2_FLAG,),
    'fixed5': ('-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=5',),
    'seed2': ('-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=10',
              '-DWRAPPER_CORE_MEMORY_ACK_DELAY_SEED=2'),
    'seed23': ('-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=10',
               '-DWRAPPER_CORE_MEMORY_ACK_DELAY_SEED=23'),
}
SIGNED_GPRS = (18, 0xFFFFFFF5, 0xFFFFFFD4, 0x7FFFFFEA,
               0xFFFFFFEA, 0xFFFFFFE7, 0xFFFFFFFD, 16,
               18, 18, 36, 36, 0xFFFFFFE7)
SIGNED_DATA = ((True, 0x100, 18), (False, 0x100, 18), (False, 0x100, 18),
               (True, 0x104, 36), (False, 0x104, 36),
               (True, 0xFC, 0xFFFFFFE7), (False, 0xFC, 0xFFFFFFE7),
               (True, 0x3C, 5))
PROFILES = {
    'baseline': {'image': IMAGE, 'gprs': EXPECTED_GPRS, 'data': EXPECTED_DATA,
                 'pins': {}},
    'signed_srai': {
        'image': SIGNED_IMAGE, 'gprs': SIGNED_GPRS, 'data': SIGNED_DATA,
        'pins': {
            'tests/fixtures/p1c_pico_alu_raw_signed.S':
                '01f643a0e651ead6bea38977284c99171764f51f00925c78f157739c49e72a27',
            'tests/fixtures/p1c_pico_alu_raw_signed.hex':
                '22309d2963dc345cf7bb22fef50336bf93947c7d1290db7bce767d5faad314ce',
        },
    },
}


class UnsupportedCandidate(ValueError):
    """The candidate does not expose this selected core/bridge profile."""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def first_mismatch(observed: list, expected: tuple, path: str) -> dict | None:
    for index in range(max(len(observed), len(expected))):
        actual = observed[index] if index < len(observed) else None
        wanted = expected[index] if index < len(expected) else None
        if actual != wanted:
            return {'path': path, 'index': index, 'expected': wanted, 'observed': actual}
    return None


def instrument(candidate: str) -> str:
    """Add a read-only terminal snapshot to the selected core instance."""
    if (candidate.count('module processorci_top (') != 1
            or candidate.count('picorv32_wb u_core (') != 1
            or candidate.count('endmodule') != 1):
        raise UnsupportedCandidate('unsupported selected Pico Single candidate structure')
    registers = ', '.join(f'u_core.picorv32_core.cpuregs[{number}]'
                          for number in REGISTERS)
    snapshot = f'''
    always @(posedge sys_clk)
      if (rst_n && core_cyc && core_stb && core_ack && core_we &&
          core_addr == 32'h0000003c)
        $display("P1C_GPR:{','.join('%08x' for _ in REGISTERS)}", {registers});
endmodule'''
    return candidate.replace('endmodule', snapshot)


def preflight(candidate: Path, expected_sha256: str,
              profile: str = 'baseline') -> tuple[dict, str]:
    if profile not in PROFILES:
        raise UnsupportedCandidate('unsupported selected Pico workload profile')
    if (not re.fullmatch(r'[0-9a-f]{64}', expected_sha256)
            or candidate.is_symlink() or not candidate.is_file()):
        raise ValueError('candidate must be a regular file with explicit SHA-256')
    raw = candidate.read_bytes()
    if sha(raw) != expected_sha256:
        raise ValueError('candidate SHA-256 differs')
    selected = {}
    source_pins = dict(SOURCE_PINS)
    if profile == 'signed_srai':
        source_pins.pop('tests/fixtures/p1c_pico_alu_raw.hex')
        source_pins.update(PROFILES[profile]['pins'])
    for role, expected in source_pins.items():
        path = Path(role) if role.startswith('/') else ROOT / role
        if path.is_symlink() or not path.is_file() or sha(path.read_bytes()) != expected:
            raise ValueError(f'selected source changed: {role}')
        selected[role] = expected
    config = json.loads(CONFIG.read_bytes())
    if (config.get('two_memory') is not False or
            config.get('top_module') != 'picorv32' or
            config.get('files') != ['picorv32.v']):
        raise ValueError('selected Pico Single config changed')
    core = CORE.read_text()
    if ('reg [31:0] cpuregs [0:regfile_size-1];' not in core or
            ') picorv32_core (' not in core):
        raise ValueError('selected GPR source path changed')
    hdl_process._require_sv_validation_backing_roles(candidate, False)
    return selected, instrument(raw.decode())


def _next_seed(state: int) -> int:
    state = (state ^ (state << 13)) & 0xFFFFFFFF
    state = (state ^ (state >> 17)) & 0xFFFFFFFF
    return (state ^ (state << 5)) & 0xFFFFFFFF


def wait_trace(stdout: str, wait_profile: str) -> tuple[str, dict | None]:
    """Check selected ACK timing and classify at most one terminal loop fetch."""
    if wait_profile not in WAIT_FLAGS or wait_profile == 'immediate':
        return stdout, {'path': 'wait_profile', 'reason': 'selected delayed profile required'}
    seed = 2 if wait_profile == 'seed2' else 23 if wait_profile == 'seed23' else 0
    fixed = {'fixed1': 1, 'fixed2': 2, 'fixed5': 5}.get(wait_profile)
    pending = None
    last_complete = -1
    for line in stdout.splitlines():
        if not line.startswith('WB_EDGE:'):
            continue
        fields = line.split(',')
        if len(fields) != 11 or fields[0] != 'WB_EDGE:core':
            return stdout, {'path': f'{wait_profile}.trace', 'reason': 'malformed selected WB edge'}
        try:
            rst, cyc, stb, ack, we = map(int, fields[1:6])
            address, cycle = int(fields[6], 16), int(fields[10])
        except ValueError:
            return stdout, {'path': f'{wait_profile}.trace',
                            'reason': 'malformed selected WB edge'}
        if any(bit not in (0, 1) for bit in (rst, cyc, stb, ack, we)):
            return stdout, {'path': f'{wait_profile}.trace',
                            'reason': 'nonbinary selected WB edge'}
        if not rst:
            pending = None
            continue
        if cyc and stb:
            if pending is None:
                draw = _next_seed(seed) if fixed is None else None
                wait = fixed if fixed is not None else 1 + draw % 10
                pending = (cycle, address, we, wait, draw)
            if ack:
                if cycle - pending[0] != 2 * pending[3]:
                    return stdout, {'path': f'{wait_profile}.delay', 'cycle': cycle,
                                    'observed_half_cycles': cycle - pending[0],
                                    'expected_half_cycles': 2 * pending[3]}
                if fixed is None:
                    seed = pending[4]
                pending = None
                last_complete = cycle
        elif pending is not None:
            return stdout, {'path': f'{wait_profile}.request', 'cycle': cycle,
                            'reason': 'request withdrew before completion'}
        elif ack:
            return stdout, {'path': f'{wait_profile}.ack', 'cycle': cycle,
                            'reason': 'unsolicited ACK'}
    if pending is not None:
        if pending[1:3] != (0x54, 0):
            return stdout, {'path': f'{wait_profile}.terminal',
                            'reason': 'only a final instruction loop fetch may remain outstanding'}
        # Do not count the one post-terminal fetch as complete. The normal
        # response monitor can then inspect the fully completed prefix.
        lines = [line for line in stdout.splitlines()
                 if not line.startswith('WB_EDGE:') or int(line.rsplit(',', 1)[1]) <= last_complete]
        stdout = '\n'.join(lines) + '\n'
    return stdout, None


def fixed2_trace(stdout: str) -> tuple[str, dict | None]:
    """Preserve the accepted fixed-two replay API."""
    return wait_trace(stdout, 'fixed2')


def assess(stdout: str, outcome: dict, calls: list[dict],
           profile: str = 'baseline', wait_profile: str = 'immediate') -> dict | None:
    """Compare one fresh run with the independent finite workload plan."""
    if profile not in PROFILES:
        return {'path': 'profile', 'reason': 'unsupported selected workload'}
    if wait_profile not in WAIT_PROFILES:
        return {'path': 'wait_profile', 'reason': 'unsupported selected wait'}
    plan = PROFILES[profile]
    if len(calls) != 2 or any(row['returncode'] != 0 for row in calls):
        return {'path': 'job.stages', 'reason': 'compile or run did not complete'}
    checked_stdout = stdout
    if wait_profile != 'immediate':
        checked_stdout, mismatch = wait_trace(stdout, wait_profile)
        if mismatch is not None:
            return mismatch
    response = monitor(checked_stdout)
    accepted = reconcile_accepted(checked_stdout)
    if response.status != 'pass':
        return {'path': 'wb.responses', 'reason': response.reason}
    if accepted.status != 'pass':
        return {'path': 'wb.accepted', 'reason': accepted.reason}
    if (wait_profile == 'immediate' and
            (accepted.accepted_count != EXPECTED_ACCEPTED or
             accepted.completion_count != EXPECTED_ACCEPTED)):
        return {'path': 'wb.counts', 'expected': EXPECTED_ACCEPTED,
                'accepted': accepted.accepted_count,
                'completed': accepted.completion_count}
    if (wait_profile == 'fixed2' and
            (accepted.accepted_count != EXPECTED_FIXED2_ACCEPTED or
             accepted.completion_count != EXPECTED_FIXED2_ACCEPTED)):
        return {'path': 'wb.counts', 'expected': EXPECTED_FIXED2_ACCEPTED,
                'accepted': accepted.accepted_count,
                'completed': accepted.completion_count}
    if (wait_profile not in ('immediate', 'fixed2') and
            (accepted.accepted_count < 30 or
             accepted.completion_count != accepted.accepted_count)):
        return {'path': 'wb.counts', 'reason': 'incomplete selected program',
                'accepted': accepted.accepted_count,
                'completed': accepted.completion_count}
    selected = [(event.we, event.addr, event.wdata if event.we else event.rdata)
                for event in response.completions
                if event.we or event.addr in (0x100, 0x104, 0xFC)]
    mismatch = first_mismatch(selected, plan['data'], 'data_events')
    if mismatch is not None:
        return mismatch
    if any(event.sel != 15 for event in response.completions if event.we):
        return {'path': 'write_select', 'reason': 'non-full selected write'}
    snapshots = re.findall(r'^P1C_GPR:([0-9a-f,]+)$', stdout, re.M)
    if len(snapshots) != 1:
        return {'path': 'terminal.gprs', 'reason': 'expected one terminal GPR snapshot',
                'observed': len(snapshots)}
    try:
        observed = [int(value, 16) for value in snapshots[0].split(',')]
    except ValueError:
        return {'path': 'terminal.gprs', 'reason': 'malformed GPR snapshot'}
    mismatch = first_mismatch(observed, plan['gprs'], 'terminal.gprs')
    if mismatch is not None:
        return mismatch
    if outcome.get('status') != 'pass' or outcome.get('smoke_only') is not True:
        return {'path': 'terminal.completion', 'reason': 'selected smoke completion absent'}
    return None


def qualify(candidate: Path, candidate_sha256: str, run_root: Path,
            profile: str = 'baseline', wait_profile: str = 'immediate') -> dict:
    """Run once in a new root, retaining raw outputs and exact job identity."""
    result = {'schema': 'p1c-pico-alu-raw-qualification/v1', 'status': 'failed',
              'case': 'PicoRV32-ALU-RAW', 'qualification_mode': 'fresh',
              'candidate': str(candidate), 'candidate_sha256': candidate_sha256,
              'profile': profile,
              'wait_profile': wait_profile,
              'run_root': str(run_root), 'first_mismatch': None,
              'legacy_signature_status': 'smoke_only'}
    calls = []
    repeat_env = None
    try:
        if wait_profile not in WAIT_PROFILES:
            raise UnsupportedCandidate('unsupported selected wait profile')
        source_pins, observed = preflight(candidate, candidate_sha256, profile)
        result['source_pins'] = source_pins
        available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
        mem_kib = int(available.group(1)) if available else 0
        tmp_free = shutil.disk_usage('/tmp').free
        result['resource_preflight'] = {'mem_available_kib': mem_kib,
                                        'tmp_free_bytes': tmp_free}
        if mem_kib < 12 * 1024 * 1024 or tmp_free < 4 * 1024**3:
            raise ValueError('insufficient memory or /tmp space')
        run_root.mkdir(parents=True, exist_ok=False)
        private_wrapper = run_root / 'processorci_pico_alu_raw.sv'
        private_wrapper.write_text(observed)
        result['instrumented_wrapper_sha256'] = sha(private_wrapper.read_bytes())
        original = hdl_process._run_capture

        def capture(cmd, cwd, env=None, timeout=None):
            nonlocal repeat_env
            started = time.monotonic()
            completed = original(cmd, cwd, env=env, timeout=timeout)
            number = len(calls) + 1
            if number == 2:
                repeat_env = env
            stdout_path = run_root / f'call-{number}.stdout'
            stderr_path = run_root / f'call-{number}.stderr'
            stdout_path.write_text(completed.stdout)
            stderr_path.write_text(completed.stderr)
            calls.append({'argv': [str(token) for token in cmd], 'cwd': str(cwd),
                          'timeout': timeout, 'returncode': completed.returncode,
                          'elapsed_seconds': round(time.monotonic() - started, 3),
                          'stdout_sha256': sha(stdout_path.read_bytes()),
                          'stderr_sha256': sha(stderr_path.read_bytes())})
            return completed

        with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
             mock.patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
            outcome = hdl_process.validate_wrapper_simulation(
                'picorv32', [str(CORE)], [], wrapper_path=private_wrapper,
                extra_flags=list(WAIT_FLAGS[wait_profile]) or None,
                config_path=CONFIG, build_dir=run_root / 'build',
                memory_file=PROFILES[profile]['image'], simulation_cycles=700, timeout=120,
                second_memory=False, validation_backing='single_shared')
            if wait_profile == 'seed2' and len(calls) == 2 and calls[1]['returncode'] == 0:
                # Reuse the exact compiled binary and environment. The seeded
                # responder has compile-time parameters, so this is a second
                # runtime sample without a second build.
                capture(calls[1]['argv'], calls[1]['cwd'], env=repeat_env,
                        timeout=calls[1]['timeout'])
        result['calls'] = calls
        result['smoke_result'] = {'status': outcome.get('status'),
                                  'smoke_only': outcome.get('smoke_only'),
                                  'stage': outcome.get('stage')}
        stdout = (run_root / 'call-2.stdout').read_text() if len(calls) >= 2 else ''
        result['first_mismatch'] = assess(stdout, outcome, calls[:2], profile, wait_profile)
        if wait_profile == 'seed2' and result['first_mismatch'] is None:
            if len(calls) != 3 or calls[2]['returncode'] != 0:
                result['first_mismatch'] = {'path': 'seed2.repeat', 'reason': 'repeat run did not complete'}
            else:
                repeated = (run_root / 'call-3.stdout').read_text()
                repeat_mismatch = assess(repeated, outcome, [calls[0], calls[2]],
                                         profile, wait_profile)
                if repeat_mismatch is not None:
                    result['first_mismatch'] = {'path': 'seed2.repeat', 'reason': repeat_mismatch}
                elif repeated != stdout:
                    result['first_mismatch'] = {'path': 'seed2.repeat',
                                                'reason': 'same seed changed raw trace'}
            result['seed_repeat_equal'] = result['first_mismatch'] is None
        checked_stdout = wait_trace(stdout, wait_profile)[0] if wait_profile != 'immediate' else stdout
        response = monitor(checked_stdout)
        accepted = reconcile_accepted(checked_stdout)
        result['accepted_count'] = accepted.accepted_count
        result['completion_count'] = accepted.completion_count
        result['wb_edge_count'] = response.edge_count
        result['peak_child_rss_kib'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        result['scratch_bytes'] = sum(path.stat().st_size for path in run_root.rglob('*')
                                      if path.is_file())
        result['status'] = 'directed' if result['first_mismatch'] is None else 'failed'
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, UnicodeError) as error:
        if isinstance(error, UnsupportedCandidate):
            result['status'] = 'unsupported'
        result['calls'] = calls
        if run_root.is_dir():
            result['scratch_bytes'] = sum(path.stat().st_size for path in run_root.rglob('*')
                                          if path.is_file())
        result['first_mismatch'] = {'path': 'preflight_or_run',
                                    'reason': f'{type(error).__name__}: {error}'}
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--candidate-sha256', required=True)
    parser.add_argument('--profile', choices=tuple(PROFILES), default='baseline')
    parser.add_argument('--wait-profile', choices=WAIT_PROFILES, default='immediate')
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output already exists')
    result = qualify(args.candidate, args.candidate_sha256, args.run_root,
                     args.profile, args.wait_profile)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write('\n')
    return 0 if result['status'] == 'directed' else 2 if result['status'] == 'unsupported' else 1


if __name__ == '__main__':
    raise SystemExit(main())
