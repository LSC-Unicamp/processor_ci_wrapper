"""Qualify one small PicoRV32 Single reset/fetch candidate, independently of smoke.

The selected RV32I profiles use reset PC zero or 0x80 and one memory image.
The candidate is explicit; no ACT runner or reference signature is imported.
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
PINS = {
    ROOT / 'core/hdl_process.py': '475dfaac3201f10cfbff9021fab30137bed85f563101e875bea5735d1aee8ae8',
    ROOT / 'core/wishbone_response_monitor.py': 'ff67afdf1a9d175c0b92bae2a3353584fab78c1a8d1e59f73adcbd3f73722d6b',
    ROOT / 'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
    ROOT / 'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
    ROOT / 'internal/soc_main.cpp': '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d',
    CORE: '0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622',
    CONFIG: '5d1ebde8a445dccafb619c42a8c10780b9bbcf96d79c13728da13091216d50d1',
    Path('/usr/bin/verilator'): 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}
# addi x1,0,0x100; lw x2,0(x1); sw x2,4(x1); lw x3,4(x1);
# sw x3,0x3c(x0); jal x0,0. Initial word at 0x100 is 5.
PROGRAM = (0x10000093, 0x0000A103, 0x0020A223,
           0x0040A183, 0x02302E23, 0x0000006F)
BASES = {'zero': 0, 'nonzero_0x80': 0x80}
# The selected Pico core may fetch the next word before a DATA response.
# Each per-port ordered plan is independent of that legal interleaving.
DATA_PLAN = ((False, 0x100, 5), (True, 0x104, 5),
             (False, 0x104, 5), (True, 0x3C, 5))


def core_plan(base: int) -> tuple:
    return tuple((False, base + 4 * index, word)
                 for index, word in enumerate(PROGRAM))


CORE_PLAN = core_plan(0)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def first_difference(observed: list, expected: tuple, path: str) -> dict | None:
    for index in range(max(len(observed), len(expected))):
        actual = observed[index] if index < len(observed) else None
        wanted = expected[index] if index < len(expected) else None
        if actual != wanted:
            return {'path': path, 'index': index, 'expected': wanted, 'observed': actual}
    return None


def instrument(source: str, base: int = 0,
               reset_guard: bool = False) -> str:
    if (source.count('module processorci_top (') != 1 or
            source.count('picorv32_wb u_core (') != 1 or
            source.count('endmodule') != 1):
        raise ValueError('unsupported selected Pico Single candidate structure')
    if base not in BASES.values():
        raise ValueError('unsupported selected reset base')
    if base:
        source = source.replace('picorv32_wb u_core (',
                                f"picorv32_wb #(.PROGADDR_RESET(32'h{base:08x})) u_core (")
    reset_observer = '''
    always @(posedge sys_clk)
      if (!rst_n) begin
        $display("P1C_RESET_EDGE:%0d,%0d,%0d", core_cyc, core_stb, core_we);
        if (core_cyc && core_stb && core_we)
          $fatal(1, "P1C reset-time write");
      end
''' if reset_guard else ''
    snapshot = reset_observer + '''
    always @(posedge sys_clk)
      if (rst_n && core_cyc && core_stb && core_ack && core_we &&
          core_addr == 32'h0000003c)
        $display("P1C_FETCH_GPR:%08x,%08x,%08x",
                 u_core.picorv32_core.cpuregs[1],
                 u_core.picorv32_core.cpuregs[2],
                 u_core.picorv32_core.cpuregs[3]);
endmodule'''
    return source.replace('endmodule', snapshot)


def preflight(candidate: Path, candidate_sha256: str,
              profile: str = 'zero',
              reset_guard: bool = False) -> tuple[dict, str]:
    if profile not in BASES:
        raise ValueError('unsupported selected fetch profile')
    if (not re.fullmatch(r'[0-9a-f]{64}', candidate_sha256) or
            candidate.is_symlink() or not candidate.is_file()):
        raise ValueError('candidate must be a regular file with explicit SHA-256')
    if sha(candidate) != candidate_sha256:
        raise ValueError('candidate SHA-256 differs')
    for path, digest in PINS.items():
        if path.is_symlink() or not path.is_file() or sha(path) != digest:
            raise ValueError(f'selected source changed: {path}')
    config = json.loads(CONFIG.read_text())
    if (config.get('two_memory') is not False or config.get('top_module') != 'picorv32'
            or config.get('files') != ['picorv32.v']):
        raise ValueError('selected Pico Single config changed')
    hdl_process._require_sv_validation_backing_roles(candidate, False)
    return {str(path): digest for path, digest in PINS.items()}, \
        instrument(candidate.read_text(), BASES[profile], reset_guard)


def image_text(base: int = 0) -> str:
    if base not in BASES.values():
        raise ValueError('unsupported selected reset base')
    words = ([0] * (base // 4) + list(PROGRAM) +
             [0] * ((0x100 - base) // 4 - len(PROGRAM)) + [5, 0])
    return ''.join(f'{word:08x}\n' for word in words)


def assess(stdout: str, outcome: dict, calls: list[dict],
           profile: str = 'zero') -> dict | None:
    if profile not in BASES:
        return {'path': 'profile', 'reason': 'unsupported selected fetch profile'}
    plan = core_plan(BASES[profile])
    if len(calls) != 2 or any(call['returncode'] != 0 for call in calls):
        return {'path': 'job.stages', 'reason': 'compile or run did not complete'}
    response, accepted = monitor(stdout), reconcile_accepted(stdout)
    if response.status != 'pass':
        return {'path': 'wb.responses', 'reason': response.reason}
    if accepted.status != 'pass':
        return {'path': 'wb.accepted', 'reason': accepted.reason}
    core_observed, data_observed = [], []
    terminal_count = 0
    for event in response.completions:
        item = (event.we, event.addr, event.wdata if event.we else event.rdata)
        if terminal_count == 0:
            if event.addr < 0x100 and not event.we and event.addr != 0x3C:
                core_observed.append(item)
            else:
                data_observed.append(item)
        elif item != plan[-1]:
            return {'path': 'post_terminal', 'expected': plan[-1], 'observed': item}
        if event.we and event.addr == 0x3C:
            terminal_count += 1
        if event.we and event.sel != 0xF:
            return {'path': 'write_select', 'observed': event.sel}
    mismatch = first_difference(core_observed, plan, 'core_fetch')
    if mismatch:
        return mismatch
    mismatch = first_difference(data_observed, DATA_PLAN, 'data_events')
    if mismatch:
        return mismatch
    if terminal_count != 1:
        return {'path': 'terminal.store_count', 'expected': 1, 'observed': terminal_count}
    snapshots = re.findall(r'^P1C_FETCH_GPR:([0-9a-fA-F,]+)$', stdout, re.M)
    if len(snapshots) != 1:
        return {'path': 'terminal.gprs', 'expected': 1, 'observed': len(snapshots)}
    try:
        values = [int(value, 16) for value in snapshots[0].split(',')]
    except ValueError:
        return {'path': 'terminal.gprs', 'reason': 'malformed snapshot'}
    mismatch = first_difference(values, (0x100, 5, 5), 'terminal.gprs')
    if mismatch:
        return mismatch
    if outcome.get('status') != 'pass' or outcome.get('smoke_only') is not True:
        return {'path': 'smoke', 'reason': 'legacy completion absent'}
    return None


def assess_reset_reassert(stdout: str, outcome: dict, calls: list[dict]) -> dict | None:
    """Check two independently completed epochs around a held reset pulse."""
    if len(calls) != 2 or any(call['returncode'] != 0 for call in calls):
        return {'path': 'job.stages', 'reason': 'compile or run did not complete'}
    response, accepted = monitor(stdout), reconcile_accepted(stdout)
    if response.status != 'pass':
        return {'path': 'wb.responses', 'reason': response.reason}
    if accepted.status != 'pass':
        return {'path': 'wb.accepted', 'reason': accepted.reason}
    observed_reset = re.findall(r'^P1C_RESET_EDGE:([01]),([01]),([01])$', stdout, re.M)
    # The first high clock is the harness's initial evaluation; Verilator
    # emits the HDL observer on the four subsequent held-reset rising edges.
    if (len(observed_reset) != 6 or
            observed_reset[:4] != [('0', '0', '0')] * 4 or
            any(row == ('1', '1', '1') for row in observed_reset[4:])):
        return {'path': 'reset.initial_and_reasserted', 'expected_count': 6,
                'observed': observed_reset}
    reset_edges = []
    for line in stdout.splitlines():
        if not line.startswith('WB_EDGE:core,0,'):
            continue
        fields = line.split(',')
        if len(fields) != 11:
            return {'path': 'reset.edge', 'reason': 'malformed reset row'}
        reset_edges.append(int(fields[-1]))
        if fields[2] == fields[3] == fields[5] == '1':
            return {'path': 'reset.write', 'cycle': int(fields[-1])}
    if reset_edges != [108, 110]:
        return {'path': 'reset.held_edges', 'expected': [108, 110],
                'observed': reset_edges}
    for epoch in (0, 1):
        events = [event for event in response.completions if event.epoch == epoch]
        if not events:
            return {'path': 'reset.epoch', 'epoch': epoch, 'reason': 'no completed work'}
        core_observed, data_observed = [], []
        terminal = 0
        for event in events:
            item = (event.we, event.addr, event.wdata if event.we else event.rdata)
            if terminal:
                if item != CORE_PLAN[-1]:
                    return {'path': 'reset.post_terminal', 'epoch': epoch,
                            'expected': CORE_PLAN[-1], 'observed': item}
            elif event.addr < 0x100 and not event.we and event.addr != 0x3C:
                core_observed.append(item)
            else:
                data_observed.append(item)
            if event.we and event.addr == 0x3C:
                terminal += 1
            if event.we and event.sel != 0xF:
                return {'path': 'reset.write_select', 'epoch': epoch,
                        'observed': event.sel}
        for observed, expected, path in ((core_observed, CORE_PLAN, 'core_fetch'),
                                         (data_observed, DATA_PLAN, 'data_events')):
            mismatch = first_difference(observed, expected, f'reset.{epoch}.{path}')
            if mismatch:
                return mismatch
        if terminal != 1:
            return {'path': 'reset.terminal', 'epoch': epoch,
                    'expected': 1, 'observed': terminal}
    if any(event.epoch not in (0, 1) for event in response.completions):
        return {'path': 'reset.epoch', 'reason': 'unexpected third epoch'}
    snapshots = re.findall(r'^P1C_FETCH_GPR:([0-9a-fA-F,]+)$', stdout, re.M)
    if len(snapshots) != 2 or any(tuple(int(value, 16) for value in row.split(',')) !=
                                  (0x100, 5, 5) for row in snapshots):
        return {'path': 'reset.terminal_gprs', 'observed': snapshots}
    if outcome.get('status') != 'pass' or outcome.get('smoke_only') is not True:
        return {'path': 'reset.smoke', 'reason': 'legacy completion absent'}
    return None


def qualify(candidate: Path, candidate_sha256: str, run_root: Path,
            profile: str = 'zero', reset_reassert: bool = False) -> dict:
    receipt = {'schema': 'p1c-pico-fetch-candidate/v1', 'status': 'failed',
               'candidate': str(candidate), 'candidate_sha256': candidate_sha256,
               'profile': profile, 'reset_reassert': reset_reassert,
               'first_mismatch': None, 'smoke_status': 'separate'}
    calls: list[dict] = []
    created = False
    try:
        if reset_reassert and profile != 'zero':
            raise ValueError('reset reassertion is selected only for zero-base profile')
        pins, instrumented = preflight(candidate, candidate_sha256, profile,
                                      reset_guard=reset_reassert)
        receipt['source_pins'] = pins
        available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
        memory_kib = int(available.group(1)) if available else 0
        tmp_free = shutil.disk_usage('/tmp').free
        receipt['resource_gate'] = {'mem_available_kib': memory_kib, 'tmp_free_bytes': tmp_free}
        if memory_kib < 12 * 1024 * 1024 or tmp_free < 4 * 1024**3:
            raise ValueError('resource gate failed')
        run_root.mkdir(parents=True, exist_ok=False)
        created = True
        private = run_root / 'candidate.sv'
        private.write_text(instrumented)
        image = run_root / 'image.hex'
        image.write_text(image_text(BASES[profile]))
        receipt['private_sha256'] = sha(private)
        receipt['image_sha256'] = sha(image)
        original = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            start = time.monotonic()
            result = original(argv, cwd, env=env, timeout=timeout)
            number = len(calls) + 1
            out = run_root / f'call-{number}.stdout'
            err = run_root / f'call-{number}.stderr'
            out.write_text(result.stdout)
            err.write_text(result.stderr)
            calls.append({'argv': [str(arg) for arg in argv], 'cwd': str(cwd),
                          'timeout': timeout, 'returncode': result.returncode,
                          'elapsed_seconds': round(time.monotonic() - start, 3),
                          'stdout_sha256': sha(out), 'stderr_sha256': sha(err)})
            return result

        selected_env = {'TRACE_WB_EDGES': '1'}
        if reset_reassert:
            selected_env.update(TEST_RESET_AT_CYCLE='108', TEST_RESET_RISING_EDGES='2')
        with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
                mock.patch.dict(os.environ, selected_env):
            outcome = hdl_process.validate_wrapper_simulation(
                'picorv32', [str(CORE)], [], wrapper_path=private,
                config_path=CONFIG, build_dir=run_root / 'build', memory_file=image,
                simulation_cycles=320, timeout=120, second_memory=False,
                validation_backing='single_shared')
        stdout = (run_root / 'call-2.stdout').read_text() if len(calls) >= 2 else ''
        receipt['calls'] = calls
        receipt['smoke_result'] = {'status': outcome.get('status'),
                                   'smoke_only': outcome.get('smoke_only'),
                                   'stage': outcome.get('stage')}
        receipt['first_mismatch'] = (assess_reset_reassert(stdout, outcome, calls)
                                     if reset_reassert else assess(stdout, outcome, calls, profile))
        receipt['status'] = 'directed' if receipt['first_mismatch'] is None else 'failed'
        receipt['peak_child_rss_kib'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        receipt['scratch_bytes'] = sum(path.stat().st_size for path in run_root.rglob('*')
                                       if path.is_file())
        if sha(candidate) != candidate_sha256 or any(sha(Path(path)) != digest
                                                     for path, digest in pins.items()):
            receipt['status'] = 'failed'
            receipt['first_mismatch'] = {'path': 'source_recheck', 'reason': 'selected bytes changed'}
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        receipt['calls'] = calls
        receipt['first_mismatch'] = {'path': 'preflight_or_run',
                                     'reason': f'{type(error).__name__}: {error}'}
    if created:
        (run_root / 'qualification.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--candidate-sha256', required=True)
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--profile', choices=tuple(BASES), default='zero')
    parser.add_argument('--reassert-reset', action='store_true')
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    if args.preflight_only:
        pins, _ = preflight(args.candidate, args.candidate_sha256, args.profile)
        print(json.dumps({'source_pins': pins, 'candidate_sha256': args.candidate_sha256}, sort_keys=True))
        return 0
    result = qualify(args.candidate, args.candidate_sha256, args.run_root,
                     args.profile, args.reassert_reset)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'directed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
