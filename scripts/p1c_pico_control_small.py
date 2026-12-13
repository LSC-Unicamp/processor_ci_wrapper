"""Run the selected small PicoRV32 branch/jump workload against a candidate.

ACT is outside this Wrapper-local Phase 1 workload.  The oracle below is an
independent path, data and terminal-state plan; the legacy tohost result stays
smoke evidence only.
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
from scripts import p1c_pico_fetch_candidate as selected

IMAGE = ROOT / 'tests/fixtures/p1c_pico_control_small.hex'
SOURCE = ROOT / 'tests/fixtures/p1c_pico_control_small.S'
IMAGE_SHA256 = 'ef6dfa2dfdb99be238a43ce48da6c24d3b1ccdb3b06fb7ff1f006018275e5aa5'
SOURCE_SHA256 = '84177da8bc6370c87d546abb9c7f025c2089925996010e1a96a4d1887d57b67e'
# Source-derived architectural path.  The selected Pico core may issue one
# read-only fall-through fetch before redirecting a taken branch or jump.
FETCH_PATH = (0, 4, 8, 12, 16, 12, 16, 12, 16, 20, 24,
              36, 64, 68, 40, 44, 48, 52, 56, 72, 76)
LOOKAHEAD_BEFORE = {5: 20, 7: 20, 11: 28, 19: 60}
DATA_PATH = ((True, 0x100, 7), (False, 0x100, 7), (True, 0x3C, 5))
GPRS = (0x100, 3, 3, 0x28, 7, 7, 11, 5)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def first_difference(actual: list, expected: tuple, path: str) -> dict | None:
    for index in range(max(len(actual), len(expected))):
        found = actual[index] if index < len(actual) else None
        wanted = expected[index] if index < len(expected) else None
        if found != wanted:
            return {'path': path, 'index': index, 'expected': wanted, 'observed': found}
    return None


def check_fetches(events: list) -> dict | None:
    """Allow only pinned read-only fall-throughs around the expected path."""
    words = [int(row, 16) for row in IMAGE.read_text().splitlines()]
    for event in events:
        if event.addr % 4 or event.addr // 4 >= len(words):
            return {'path': 'fetch.address', 'observed': event.addr}
        expected_word = words[event.addr // 4]
        if event.rdata != expected_word:
            return {'path': 'fetch.word', 'address': event.addr,
                    'expected': expected_word, 'observed': event.rdata}
    addresses = [event.addr for event in events]
    cursor = 0
    for index, expected in enumerate(FETCH_PATH):
        optional = LOOKAHEAD_BEFORE.get(index)
        if optional is not None and cursor < len(addresses) and addresses[cursor] == optional:
            cursor += 1
        observed = addresses[cursor] if cursor < len(addresses) else None
        if observed != expected:
            return {'path': 'fetch.path', 'index': index,
                    'expected': expected, 'observed': observed}
        cursor += 1
    if any(address not in (76, 80) for address in addresses[cursor:]):
        return {'path': 'fetch.post_loop', 'observed': addresses[cursor:]}
    return None


def preflight(candidate: Path, candidate_sha256: str) -> tuple[dict, str]:
    pins, _ = selected.preflight(candidate, candidate_sha256)
    for path, expected in ((SOURCE, SOURCE_SHA256), (IMAGE, IMAGE_SHA256)):
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            raise ValueError(f'small control program changed: {path}')
        pins[str(path)] = expected
    source = candidate.read_text()
    snapshot = '''
    always @(posedge sys_clk)
      if (rst_n && core_cyc && core_stb && core_ack && core_we &&
          core_addr == 32'h0000003c)
        $display("P1C_CONTROL_GPR:%08x,%08x,%08x,%08x,%08x,%08x,%08x,%08x",
                 u_core.picorv32_core.cpuregs[1],
                 u_core.picorv32_core.cpuregs[2],
                 u_core.picorv32_core.cpuregs[3],
                 u_core.picorv32_core.cpuregs[5],
                 u_core.picorv32_core.cpuregs[6],
                 u_core.picorv32_core.cpuregs[7],
                 u_core.picorv32_core.cpuregs[8],
                 u_core.picorv32_core.cpuregs[9]);
endmodule'''
    return pins, source.replace('endmodule', snapshot)


def assess(stdout: str, smoke: dict, calls: list[dict]) -> dict | None:
    if len(calls) != 2 or any(call.get('returncode') != 0 for call in calls):
        return {'path': 'job.stages', 'reason': 'compile or run did not complete'}
    response, accepted = monitor(stdout), reconcile_accepted(stdout)
    if response.status != 'pass':
        return {'path': 'wb.responses', 'reason': response.reason}
    if accepted.status != 'pass':
        return {'path': 'wb.accepted', 'reason': accepted.reason}
    if accepted.accepted_count != accepted.completion_count:
        return {'path': 'wb.counts', 'accepted': accepted.accepted_count,
                'completed': accepted.completion_count}
    fetches, data = [], []
    for event in response.completions:
        if not event.we and event.addr < 0x100:
            fetches.append(event)
        else:
            data.append((event.we, event.addr, event.wdata if event.we else event.rdata))
            if event.we and event.sel != 0xF:
                return {'path': 'data.select', 'address': event.addr, 'observed': event.sel}
    mismatch = check_fetches(fetches)
    if mismatch:
        return mismatch
    mismatch = first_difference(data, DATA_PATH, 'data.events')
    if mismatch:
        return mismatch
    snapshots = re.findall(r'^P1C_CONTROL_GPR:([0-9a-fA-F,]+)$', stdout, re.M)
    if len(snapshots) != 1:
        return {'path': 'terminal.gprs', 'expected': 1, 'observed': len(snapshots)}
    try:
        values = [int(value, 16) for value in snapshots[0].split(',')]
    except ValueError:
        return {'path': 'terminal.gprs', 'reason': 'malformed snapshot'}
    mismatch = first_difference(values, GPRS, 'terminal.gprs')
    if mismatch:
        return mismatch
    if smoke.get('status') != 'pass' or smoke.get('smoke_only') is not True:
        return {'path': 'smoke', 'reason': 'legacy completion absent'}
    return None


def qualify(candidate: Path, candidate_sha256: str, run_root: Path) -> dict:
    result = {'schema': 'p1c-pico-control-small/v1', 'status': 'failed',
              'candidate': str(candidate), 'candidate_sha256': candidate_sha256,
              'first_mismatch': None, 'smoke_status': 'separate'}
    calls: list[dict] = []
    try:
        pins, instrumented = preflight(candidate, candidate_sha256)
        result['source_pins'] = pins
        available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
        mem_kib = int(available.group(1)) if available else 0
        tmp_free = shutil.disk_usage('/tmp').free
        result['resource_gate'] = {'mem_available_kib': mem_kib, 'tmp_free_bytes': tmp_free}
        if mem_kib < 12 * 1024 * 1024 or tmp_free < 4 * 1024**3:
            raise ValueError('resource gate failed')
        run_root.mkdir(parents=True, exist_ok=False)
        private = run_root / 'candidate.sv'
        private.write_text(instrumented)
        original = hdl_process._run_capture

        def capture(argv, cwd, env=None, timeout=None):
            start = time.monotonic()
            outcome = original(argv, cwd, env=env, timeout=timeout)
            number = len(calls) + 1
            out, err = run_root / f'call-{number}.stdout', run_root / f'call-{number}.stderr'
            out.write_text(outcome.stdout)
            err.write_text(outcome.stderr)
            calls.append({'argv': [str(token) for token in argv], 'cwd': str(cwd),
                          'timeout': timeout, 'returncode': outcome.returncode,
                          'elapsed_seconds': round(time.monotonic() - start, 3),
                          'stdout_sha256': digest(out), 'stderr_sha256': digest(err)})
            return outcome

        with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
                mock.patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
            smoke = hdl_process.validate_wrapper_simulation(
                'picorv32', [str(selected.CORE)], [], wrapper_path=private,
                config_path=selected.CONFIG, build_dir=run_root / 'build',
                memory_file=IMAGE, simulation_cycles=320, timeout=120,
                second_memory=False, validation_backing='single_shared')
        stdout = (run_root / 'call-2.stdout').read_text() if len(calls) >= 2 else ''
        result['calls'] = calls
        result['smoke_result'] = {key: smoke.get(key) for key in ('status', 'stage', 'smoke_only')}
        result['first_mismatch'] = assess(stdout, smoke, calls)
        result['accepted_count'] = reconcile_accepted(stdout).accepted_count
        result['completion_count'] = reconcile_accepted(stdout).completion_count
        result['peak_child_rss_kib'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        result['scratch_bytes'] = sum(path.stat().st_size for path in run_root.rglob('*') if path.is_file())
        if digest(candidate) != candidate_sha256 or any(digest(Path(path)) != expected
                                                   for path, expected in pins.items()):
            result['first_mismatch'] = {'path': 'source_recheck', 'reason': 'selected bytes changed'}
        result['status'] = 'directed' if result['first_mismatch'] is None else 'failed'
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        result['calls'] = calls
        result['first_mismatch'] = {'path': 'preflight_or_run',
                                    'reason': f'{type(error).__name__}: {error}'}
    if run_root.is_dir():
        (run_root / 'qualification.json').write_text(json.dumps(result, indent=2) + '\n')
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
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    return 0 if result['status'] == 'directed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
