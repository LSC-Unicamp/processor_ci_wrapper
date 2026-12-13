"""Qualify one selected PicoRV32 Single candidate with a small subword program."""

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
from scripts import p1c_pico_alu_raw_qualify as base


IMAGE = ROOT / 'tests/fixtures/p1c_pico_subword_small.hex'
ASSEMBLY = ROOT / 'tests/fixtures/p1c_pico_subword_small.S'
PINS = {
    ASSEMBLY: '5affd85ff838b0d2934191b31e729a61ccc67950d4f3735da89cc41273bbde8b',
    IMAGE: 'c1b020de784c187dc497b1d697d9a32d9d5f1fe62bc1fdb789d3c843dc939b5b',
}
REGISTERS = tuple(range(1, 14))
GPRS = (0x100, 0x11223344, 0xffffffff, 0x8765, 0xffffffff,
        0xff, 0xffff8765, 0x8765, 0xffffff87, 0x87,
        0x8765ff44, 0x8765ff44, 5)
DATA = (
    (1, 0x100, 0xf, 0x11223344),
    (1, 0x100, 0x2, 0xffffffff),
    (1, 0x100, 0xc, 0x87658765),
    *((0, 0x100, 0, 0x8765ff44) for _ in range(7)),
    (1, 0x104, 0xf, 0x8765ff44),
    (0, 0x104, 0, 0x8765ff44),
    (1, 0x3c, 0xf, 5),
)
FINAL_WORDS = {0x100: 0x8765ff44, 0x104: 0x8765ff44}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def instrument(candidate: str) -> str:
    if (candidate.count('module processorci_top (') != 1 or
            candidate.count('picorv32_wb u_core (') != 1 or
            candidate.count('endmodule') != 1):
        raise base.UnsupportedCandidate('selected Pico Single structure changed')
    registers = ', '.join(f'u_core.picorv32_core.cpuregs[{n}]' for n in REGISTERS)
    snapshot = f'''
    always @(posedge sys_clk)
      if (rst_n && core_cyc && core_stb && core_ack && core_we &&
          core_addr == 32'h0000003c)
        $display("P1C_SUBWORD_GPR:{','.join('%08x' for _ in REGISTERS)}", {registers});
endmodule'''
    return candidate.replace('endmodule', snapshot)


def preflight(candidate: Path, candidate_sha256: str) -> tuple[dict, str]:
    shared, _ = base.preflight(candidate, candidate_sha256)
    for path, digest in PINS.items():
        if path.is_symlink() or not path.is_file() or sha(path.read_bytes()) != digest:
            raise ValueError(f'subword program changed: {path.name}')
    return {**shared, **{str(path.relative_to(ROOT)): digest for path, digest in PINS.items()}}, \
        instrument(candidate.read_text())


def assess(stdout: str, outcome: dict, calls: list[dict]) -> dict | None:
    """Require exact data operations, byte state, GPRs and all bus completions."""
    if len(calls) != 2 or any(call['returncode'] != 0 for call in calls):
        return {'path': 'job.stages', 'reason': 'compile or run failed'}
    responses = monitor(stdout)
    accepted = reconcile_accepted(stdout)
    if responses.status != 'pass':
        return {'path': 'wb.responses', 'reason': responses.reason}
    if accepted.status != 'pass':
        return {'path': 'wb.accepted', 'reason': accepted.reason}
    if not responses.completions or accepted.accepted_count != accepted.completion_count:
        return {'path': 'wb.counts', 'reason': 'missing completed response'}
    words = [int(line, 16) for line in IMAGE.read_text().splitlines()]
    data = []
    memory: dict[int, int] = {}
    for event in responses.completions:
        if not event.we and event.addr < 0x100:
            index = event.addr // 4
            if (event.addr % 4 or index >= 21 or event.sel != 0 or
                    event.rdata != words[index]):
                return {'path': 'instruction_fetch', 'address': event.addr,
                        'observed': event.rdata}
            continue
        observed = (int(event.we), event.addr, event.sel,
                    event.wdata if event.we else event.rdata)
        data.append(observed)
        if event.we and event.addr in (0x100, 0x104):
            prior = memory.get(event.addr, 0)
            for lane in range(4):
                if event.sel & (1 << lane):
                    byte_mask = 0xff << (8 * lane)
                    prior = (prior & ~byte_mask) | (event.wdata & byte_mask)
            memory[event.addr] = prior
    mismatch = base.first_mismatch(data, DATA, 'data_events')
    if mismatch is not None:
        return mismatch
    if memory != FINAL_WORDS:
        return {'path': 'final.memory', 'expected': FINAL_WORDS, 'observed': memory}
    snapshots = re.findall(r'^P1C_SUBWORD_GPR:([0-9a-f,]+)$', stdout, re.M)
    if len(snapshots) != 1:
        return {'path': 'terminal.gprs', 'expected_count': 1,
                'observed_count': len(snapshots)}
    observed_gprs = [int(value, 16) for value in snapshots[0].split(',')]
    mismatch = base.first_mismatch(observed_gprs, GPRS, 'terminal.gprs')
    if mismatch is not None:
        return mismatch
    if outcome.get('status') != 'pass' or outcome.get('smoke_only') is not True:
        return {'path': 'terminal.completion', 'reason': 'terminal store was not observed'}
    return None


def qualify(candidate: Path, candidate_sha256: str, run_root: Path) -> dict:
    result = {'schema': 'p1c-pico-subword-small/v1', 'status': 'failed',
              'case': 'PicoRV32-subword-small', 'candidate': str(candidate),
              'candidate_sha256': candidate_sha256, 'run_root': str(run_root),
              'legacy_signature_status': 'smoke_only', 'first_mismatch': None}
    calls: list[dict] = []
    try:
        pins, observed = preflight(candidate, candidate_sha256)
        result['source_pins'] = pins
        available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
        mem_kib = int(available.group(1)) if available else 0
        tmp_free = shutil.disk_usage('/tmp').free
        result['resource_preflight'] = {'mem_available_kib': mem_kib,
                                        'tmp_free_bytes': tmp_free}
        if mem_kib < 12 * 1024 * 1024 or tmp_free < 4 * 1024**3:
            raise ValueError('insufficient memory or /tmp space')
        run_root.mkdir(parents=True, exist_ok=False)
        private_wrapper = run_root / 'processorci_pico_subword.sv'
        private_wrapper.write_text(observed)
        result['instrumented_wrapper_sha256'] = sha(private_wrapper.read_bytes())
        original = hdl_process._run_capture

        def capture(cmd, cwd, env=None, timeout=None):
            started = time.monotonic()
            completed = original(cmd, cwd, env=env, timeout=timeout)
            number = len(calls) + 1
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
                'picorv32', [str(base.CORE)], [], wrapper_path=private_wrapper,
                config_path=base.CONFIG, build_dir=run_root / 'build',
                memory_file=IMAGE, simulation_cycles=700, timeout=120,
                second_memory=False, validation_backing='single_shared')
        stdout = (run_root / 'call-2.stdout').read_text() if len(calls) >= 2 else ''
        result['calls'] = calls
        result['smoke_result'] = {'status': outcome.get('status'),
                                  'smoke_only': outcome.get('smoke_only'),
                                  'stage': outcome.get('stage')}
        result['first_mismatch'] = assess(stdout, outcome, calls)
        response, accepted = monitor(stdout), reconcile_accepted(stdout)
        result['accepted_count'] = accepted.accepted_count
        result['completion_count'] = accepted.completion_count
        result['wb_edge_count'] = response.edge_count
        result['status'] = 'directed' if result['first_mismatch'] is None else 'failed'
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, UnicodeError) as error:
        result['status'] = 'unsupported' if isinstance(error, base.UnsupportedCandidate) else 'failed'
        result['calls'] = calls
        result['first_mismatch'] = {'path': 'preflight_or_run',
                                    'reason': f'{type(error).__name__}: {error}'}
    if run_root.is_dir():
        result['scratch_bytes'] = sum(path.stat().st_size for path in run_root.rglob('*')
                                      if path.is_file())
    result['peak_child_rss_kib'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--candidate-sha256', required=True)
    parser.add_argument('--run-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('output already exists')
    result = qualify(args.candidate, args.candidate_sha256, args.run_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x') as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write('\n')
    return 0 if result['status'] == 'directed' else 2 if result['status'] == 'unsupported' else 1


if __name__ == '__main__':
    raise SystemExit(main())
