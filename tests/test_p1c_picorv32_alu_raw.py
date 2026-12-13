"""One real PicoRV32 directed ALU, dependency and repeated RAW workload."""

from __future__ import annotations

import hashlib
import gzip
import json
import os
import re
import shutil
import time
from dataclasses import asdict
from pathlib import Path
from unittest import mock

import pytest

from core import hdl_process
from core.wishbone_response_monitor import monitor, reconcile_accepted
import test_p1b_picorv32_native_single as native


ROOT = Path(__file__).resolve().parents[1]
ASSEMBLY = ROOT / 'tests/fixtures/p1c_pico_alu_raw.S'
IMAGE = ROOT / 'tests/fixtures/p1c_pico_alu_raw.hex'
PINS = {ASSEMBLY: 'a8bc62825b10f7d50c26eb56074cb3b48c2350ce3c78ceb7156a393b0c074001',
        IMAGE: 'ed3ab06a4a3cf12a8a442d71a036e5c71d563c1a786a0bb9a4793ca1fcae5da4'}
GPRS = {4: 18, 5: 11, 6: 44, 7: 22, 8: 22, 9: 25, 10: 15,
        11: 2, 12: 18, 13: 18, 14: 36, 15: 36, 16: 25}
DATA = [(True, 0x100, 18), (False, 0x100, 18), (False, 0x100, 18),
        (True, 0x104, 36), (False, 0x104, 36),
        (True, 0xFC, 25), (False, 0xFC, 25), (True, 0x3C, 5)]
SAVED = ROOT / 'docs/p1c-pico-alu-raw-2026-12-13.json'
SAVED_SHA256 = 'c8062250d8220f554e01a1f1e1e058d5a34dfc1efc4e3f1a0e3427657eb14a2c'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stable_source_pins(pins: dict[str, str], repository_root: Path) -> dict[str, str]:
    """Compare repository files by role while retaining exact external paths."""
    stable = {}
    for name, digest in pins.items():
        path = Path(name)
        try:
            role = f'wrapper/{path.relative_to(repository_root)}'
        except ValueError:
            role = str(path)
        assert role not in stable
        stable[role] = digest
    return stable


def observed_bridge() -> str:
    source = native.WRAPPER.read_text()
    assert source.count('endmodule') == 1
    registers = ', '.join(f'u_core.picorv32_core.cpuregs[{number}]'
                          for number in GPRS)
    snapshot = f'''
    // Test-only terminal snapshot after all directed ALU/RAW effects.
    always @(posedge sys_clk)
      if (rst_n && core_cyc && core_stb && core_ack && core_we &&
          core_addr == 32'h0000003c)
        $display("P1C_GPR:{','.join('%08x' for _ in GPRS)}", {registers});
endmodule'''
    return source.replace('endmodule', snapshot)


def preflight() -> dict[str, str]:
    pins = native.preflight()
    for path, expected in PINS.items():
        assert sha(path) == expected, path
        pins[str(path)] = expected
    words = [int(line, 16) for line in IMAGE.read_text().splitlines()]
    assert len(words) == 66 and words[0] == 0x10000093
    assert words[0x50 // 4] == 0x03102E23  # terminal SW x17, 60(x0)
    assert words[0x54 // 4] == 0x0000006F  # bounded terminal loop
    assert words[0x100 // 4:0x108 // 4] == [0, 0]
    core = native.CORE.read_text()
    assert 'reg [31:0] cpuregs [0:regfile_size-1];' in core
    assert ') picorv32_core (' in core
    return pins


def directed_effects(completions) -> list[tuple[bool, int, int]]:
    addresses = {0x100, 0x104, 0xFC}
    return [(event.we, event.addr, event.wdata if event.we else event.rdata)
            for event in completions if event.we or event.addr in addresses]


def test_source_pinned_program_and_expected_state():
    preflight()
    assert GPRS[4] == 7 + 11 and GPRS[5] == GPRS[4] - 7
    assert GPRS[6] == GPRS[5] << 2 and GPRS[9] == GPRS[4] ^ GPRS[5]
    assert GPRS[14] == GPRS[12] + GPRS[13]
    assert DATA[-1] == (True, 0x3C, 5)


def test_saved_real_run_replays_accepted_responses_and_terminal_gprs():
    pins = preflight()
    assert sha(SAVED) == SAVED_SHA256
    saved = json.loads(SAVED.read_text())
    assembly_paths = [Path(path) for path in saved['source_pins']
                      if path.endswith('/tests/fixtures/p1c_pico_alu_raw.S')]
    assert len(assembly_paths) == 1
    saved_root = assembly_paths[0].parents[2]
    assert stable_source_pins(saved['source_pins'], saved_root) == stable_source_pins(pins, ROOT)
    archive = ROOT / 'docs/p1c-pico-alu-raw-2026-12-13.stdout.gz'
    assert sha(archive) == saved['stdout_gz_sha256']
    stdout = gzip.decompress(archive.read_bytes())
    assert hashlib.sha256(stdout).hexdigest() == saved['stdout_sha256']
    response = monitor(stdout.decode())
    accepted = reconcile_accepted(stdout.decode())
    assert response.status == accepted.status == 'pass'
    assert accepted.accepted_count == accepted.completion_count == 70
    assert directed_effects(response.completions) == DATA
    values = re.findall(r'^P1C_GPR:([0-9a-f,]+)$', stdout.decode(), re.M)
    assert len(values) == 1
    assert [int(value, 16) for value in values[0].split(',')] == list(GPRS.values())
    assert saved['first_mismatch'] is None and saved['smoke_only'] is True


@pytest.mark.skipif(os.environ.get('RUN_P1C_PICO_ALU_RAW') != '1',
                    reason='requires coordinated Wrapper simulator slot')
def test_real_pico_alu_raw(tmp_path: Path):
    pins = preflight()
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    root = Path(os.environ.get('P1C_PICO_ALU_RAW_ROOT', str(tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    wrapper = root / 'processorci_pico_alu_raw.sv'
    wrapper.write_text(observed_bridge())
    calls = []
    original = hdl_process._run_capture

    def capture(cmd, cwd, env=None, timeout=None):
        started = time.monotonic()
        result = original(cmd, cwd, env=env, timeout=timeout)
        number = len(calls) + 1
        (root / f'call-{number}.stdout').write_text(result.stdout)
        (root / f'call-{number}.stderr').write_text(result.stderr)
        calls.append({'argv': [str(part) for part in cmd], 'cwd': str(cwd),
                      'timeout': timeout, 'returncode': result.returncode,
                      'elapsed_seconds': round(time.monotonic() - started, 3),
                      'stdout_sha256': sha(root / f'call-{number}.stdout'),
                      'stderr_sha256': sha(root / f'call-{number}.stderr')})
        return result

    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
         mock.patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
        outcome = hdl_process.validate_wrapper_simulation(
            'picorv32', [str(native.CORE)], [], wrapper_path=wrapper,
            config_path=native.CONFIG, build_dir=root / 'build', memory_file=IMAGE,
            simulation_cycles=700, timeout=120, second_memory=False,
            validation_backing='single_shared')
    stdout = (root / 'call-2.stdout').read_text() if len(calls) >= 2 else ''
    response = monitor(stdout)
    accepted = reconcile_accepted(stdout)
    values = re.findall(r'^P1C_GPR:([0-9a-f,]+)$', stdout, re.M)
    observed_gprs = ([int(value, 16) for value in values[0].split(',')]
                     if len(values) == 1 else None)
    observed_data = directed_effects(response.completions)
    receipt = {'schema': 'p1c-pico-alu-raw/v1', 'pins': pins,
               'wrapper_sha256': sha(wrapper), 'image_sha256': sha(IMAGE),
               'expected_gprs': GPRS, 'observed_gprs': observed_gprs,
               'expected_data': DATA, 'observed_data': observed_data,
               'calls': calls, 'outcome': outcome,
               'monitor': {**asdict(response),
                           'completions': [asdict(c) for c in response.completions]},
               'accepted_reconciliation': asdict(accepted),
               'scratch_bytes': sum(path.stat().st_size for path in root.rglob('*')
                                    if path.is_file())}
    (root / 'checkpoint.json').write_text(json.dumps(receipt, indent=2) + '\n')
    assert len(calls) == 2 and all(call['returncode'] == 0 for call in calls)
    assert outcome['status'] == 'pass' and outcome['smoke_only'] is True
    assert response.status == 'pass', response.reason
    assert accepted.status == 'pass', accepted.reason
    assert observed_data == DATA
    assert observed_gprs == list(GPRS.values())
    assert all(c.sel == 0xF for c in response.completions if c.we)
