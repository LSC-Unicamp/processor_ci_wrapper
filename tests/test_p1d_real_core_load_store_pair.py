"""One opt-in same-program CV32E40S/NEORV32 response comparison."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core import hdl_process
from core.neorv32_record_binding import SOURCES


BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
PROGRAM = (0x10000093, 0x0000A103, 0x0020A223, 0x02202E23, 0x0000006F)
VALUE = 5
DATA_EVENTS = (
    ('read', 0x100, VALUE),
    ('write', 0x104, VALUE),
    ('write', 0x3C, VALUE),
)
CV_CPP = r'''#include <verilated.h>
#include "Vverification_top.h"
#include <cstdio>
int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  Vverification_top top;
  top.clk = 0; top.rst_n = 0;
  int last_kind = -1; unsigned last_addr = 0, last_value = 0;
  for (int cycle = 0; cycle < 4000; ++cycle) {
    top.clk = !top.clk;
    if (cycle == 10) top.rst_n = 1;
    top.eval();
    if (top.clk && top.rst_n && top.cyc && top.stb) {
      int kind = top.we ? 1 : 0;
      unsigned value = top.we ? top.data_out : top.data_in;
      if (kind != last_kind || top.addr != last_addr || value != last_value) {
        std::printf("P1D_EVENT:%d,%08X,%08X,%d\n", kind, top.addr, value, cycle);
        last_kind = kind; last_addr = top.addr; last_value = value;
      }
      if (kind && top.addr == 0x3C) {
        std::printf("P1D_COMPLETE:%08X\n", value);
        std::printf("0x%08X,0x%08X,%d\n", top.addr, value, cycle);
        return 0;
      }
    }
  }
  std::puts("P1D_TIMEOUT");
  return 1;
}
'''


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(events: list[dict]) -> list[tuple[str, int, int]]:
    """Collapse repeated sampling of one held request, preserving event order."""
    result = []
    for event in events:
        item = (event['kind'], event['address'], event['value'])
        if not result or item != result[-1]:
            result.append(item)
    return result


def mismatch(events: list[dict]) -> dict | None:
    observed = normalize(events)
    for index, expected in enumerate(DATA_EVENTS):
        actual = observed[index] if index < len(observed) else None
        if actual != expected:
            return {'index': index, 'expected': expected, 'observed': actual}
    if len(observed) != len(DATA_EVENTS):
        return {'index': len(DATA_EVENTS), 'expected': None,
                'observed': observed[len(DATA_EVENTS)]}
    return None


def resource_gate() -> dict:
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available
    mem_kib = int(available.group(1))
    free = shutil.disk_usage('/tmp').free
    assert mem_kib >= 12 * 1024 * 1024 and free >= 4 * 1024**3
    return {'mem_available_kib': mem_kib, 'tmp_free_bytes': free}


def cv_case(root: Path) -> None:
    """Subprocess boundary keeps RV-Bench's historical core module private."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import p0_cv32e40s_arch_differential as prior

    root.mkdir(parents=True)
    record = {'case': 'CV32E40S-SV', 'status': 'unsupported', 'calls': [],
              'resource_gate': resource_gate()}
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2))
    actual_revision = prior.git(BENCH, 'rev-parse', 'HEAD').decode().strip()
    # The containing RV-Bench checkout advanced, but selected core/config/C
    # wrapper inputs must retain their accepted bytes and revision.
    assert actual_revision == '218473a77b9b0baeadc6166145465ab6386afa2c'
    original_verify = prior.verify_pins

    def verify_selected(actual: dict, expected: dict = prior.PINS) -> None:
        original_verify(actual, dict(expected, rv_bench_revision=actual_revision))

    prior.verify_pins = verify_selected
    pins, wrappers, _, top, _, _, _ = prior.preflight()
    assert sha(BENCH / 'overlay/cv32e40s/wrappers/cv32e40s.sv') == prior.PINS['reference_wrapper_sha256']
    assert prior.sha(wrappers['C']) == prior.PINS['reference_wrapper_sha256']
    record['pins'] = dict(pins, rv_bench_revision=actual_revision)
    record['wrapper_sha256'] = prior.sha(wrappers['C'])

    internal = root / 'internal'
    shutil.copytree(prior.INTERNAL, internal)
    image = [0] * 131072
    image[:len(PROGRAM)] = PROGRAM
    image[0x100 // 4] = VALUE
    memory_file = internal / 'memory.hex'
    memory_file.write_text(''.join(f'{word:08x}\n' for word in image))
    (internal / 'verification_top.sv').write_text(top)
    (internal / 'soc_main.cpp').write_text(CV_CPP)
    record['image_sha256'] = sha(memory_file)
    record['top_sha256'] = sha(internal / 'verification_top.sv')
    record['cpp_sha256'] = sha(internal / 'soc_main.cpp')
    wrapper = root / 'cv32e40s.sv'
    wrapper.write_bytes(wrappers['C'])
    import types
    package = types.ModuleType('core')
    package.__path__ = [str(BENCH / 'tools/wrappers/core')]
    package.BUILD_DIR = str(root / 'build')
    package.INTERNAL_DIR = str(internal)
    sys.modules['core'] = package
    sys.path.insert(0, str(BENCH / 'tools/wrappers'))
    from core import hdl_process as legacy

    raw_capture = legacy._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        call = {'argv': [str(item) for item in argv], 'cwd': str(cwd), 'timeout': timeout}
        record['calls'].append(call)
        result = raw_capture(argv, cwd, env=env, timeout=timeout)
        call.update(returncode=result.returncode,
                    stdout_sha256=prior.sha(result.stdout.encode()),
                    stderr_sha256=prior.sha(result.stderr.encode()))
        (root / f'call-{len(record["calls"])}.stdout').write_text(result.stdout)
        (root / f'call-{len(record["calls"])}.stderr').write_text(result.stderr)
        return result

    legacy._run_capture = capture
    legacy.BUILD_DIR = package.BUILD_DIR
    legacy.INTERNAL_DIR = package.INTERNAL_DIR
    legacy.EXPECTED_SIGNATURE = (0x3C, VALUE)
    config = json.loads(prior.CONFIG.read_text())
    files = [str(prior.CORE / name) for name in (config.get('sim_files') or config['files'])]
    includes = [f'-I{prior.CORE}'] + [f'-I{prior.CORE / name}' for name in config['include_dirs']]
    outcome = legacy.validate_wrapper_simulation(
        'cv32e40s', files, includes, wrapper_path=wrapper,
        config_path=prior.CONFIG, second_memory=True, build_dir=root / 'build',
        simulation_cycles=4000, timeout=120, memory_file=memory_file,
    )
    stdout = (root / f'call-{len(record["calls"])}.stdout').read_text() if record['calls'] else ''
    events = []
    for line in stdout.splitlines():
        if line.startswith('P1D_EVENT:'):
            kind, addr, value, cycle = line.split(':', 1)[1].split(',')
            events.append({'kind': 'write' if kind == '1' else 'read',
                           'address': int(addr, 16), 'value': int(value, 16),
                           'cycle': int(cycle)})
    record.update(status=outcome['status'], stage=outcome['stage'],
                  reason=outcome['reason'], events=events,
                  first_mismatch=mismatch(events),
                  completion='P1D_COMPLETE:00000005' in stdout,
                  scratch_bytes=sum(p.stat().st_size for p in root.rglob('*') if p.is_file()))
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')


def neo_events(vcd: Path) -> list[dict]:
    sys.path.insert(0, str(ROOT / 'tests'))
    import test_p4c_neorv32_selected_response_pair as prior
    events = []
    for sample in prior.snapshots(vcd):
        if sample.get('data_mem_cyc') != '1' or sample.get('data_mem_stb') != '1' or sample.get('data_mem_ack') != '1':
            continue
        addr = int(sample['data_mem_addr[31:0]'], 2)
        write = sample['data_mem_we'] == '1'
        value = int(sample[f'data_mem_{"data_out" if write else "data_in"}[31:0]'], 2)
        event = {'kind': 'write' if write else 'read', 'address': addr,
                 'value': value, 'time_fs': int(sample['_time_fs'])}
        if not events or (event['kind'], addr, value) != (
                events[-1]['kind'], events[-1]['address'], events[-1]['value']):
            events.append(event)
    return events


def neo_case(root: Path) -> dict:
    sys.path.insert(0, str(ROOT / 'tests'))
    import test_p4c_neorv32_selected_response_pair as prior
    pins = prior.preflight()
    source = BENCH / 'cores/neorv32'
    root.mkdir(parents=True)
    instruction = root / 'instruction.hex'
    instruction.write_text(''.join(f'{word:08x}\n' for word in PROGRAM))
    data = root / 'data.hex'
    data.write_text('00000000\n' * (0x100 // 4) + f'{VALUE:08x}\n')
    record = {'case': 'NEORV32-VHDL', 'status': 'unsupported', 'pins': pins,
              'resource_gate': resource_gate(), 'image_sha256': sha(instruction),
              'data_image_sha256': sha(data), 'calls': []}
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2))
    raw_capture = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        call = {'argv': [str(item) for item in argv], 'cwd': str(cwd), 'timeout': timeout}
        record['calls'].append(call)
        result = raw_capture(argv, cwd, env=env, timeout=timeout)
        call.update(returncode=result.returncode,
                    stdout_sha256=hashlib.sha256(result.stdout.encode()).hexdigest(),
                    stderr_sha256=hashlib.sha256(result.stderr.encode()).hexdigest())
        (root / f'call-{len(record["calls"])}.stdout').write_text(result.stdout)
        (root / f'call-{len(record["calls"])}.stderr').write_text(result.stderr)
        return result

    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture):
        outcome = hdl_process.validate_wrapper_simulation(
            'neorv32', [str(source / relative) for relative, _ in SOURCES], [],
            wrapper_path=prior.WRAPPER, build_dir=root / 'build', second_memory=True,
            is_vhdl=True, vhdl_standard='08', vhdl_work_library='neorv32',
            memory_file=instruction, data_memory_file=data,
            simulation_cycles=2000, timeout=120,
        )
    vcd = root / 'build/build/top.vcd'
    events = neo_events(vcd) if vcd.is_file() else []
    record.update(status=outcome['status'], stage=outcome['stage'],
                  reason=outcome['reason'], events=events,
                  first_mismatch=mismatch(events),
                  vcd_sha256=sha(vcd) if vcd.is_file() else None,
                  scratch_bytes=sum(p.stat().st_size for p in root.rglob('*') if p.is_file()))
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
    return record


def test_pure_shared_expectation():
    assert PROGRAM == (0x10000093, 0x0000A103, 0x0020A223, 0x02202E23, 0x0000006F)
    assert mismatch([{'kind': kind, 'address': addr, 'value': value}
                     for kind, addr, value in DATA_EVENTS]) is None
    assert mismatch([{'kind': 'read', 'address': 0x100, 'value': 6}]) == {
        'index': 0, 'expected': DATA_EVENTS[0], 'observed': ('read', 0x100, 6)}


@pytest.mark.skipif(os.environ.get('RUN_P1D_REAL_CORE_PAIR') != '1',
                    reason='requires exclusive Wrapper simulator slot')
def test_real_core_pair(tmp_path: Path):
    root = Path(os.environ.get('P1D_PAIR_ROOT', tmp_path))
    root.mkdir(parents=True, exist_ok=True)
    gate = resource_gate()
    subprocess.run([sys.executable, str(Path(__file__)), '--cv-case', str(root / 'cv')],
                   cwd=ROOT, capture_output=True, text=True, timeout=240, check=True)
    cv = json.loads((root / 'cv/checkpoint.json').read_text())
    neo = neo_case(root / 'neo')
    pair = {'schema': 'p1d-real-core-load-store-pair/v1', 'foundation': 'b7d6af3',
            'resource_gate': gate, 'program': [f'{word:08x}' for word in PROGRAM],
            'expected_data_events': DATA_EVENTS,
            'cv': {'status': cv['status'], 'first_mismatch': cv['first_mismatch'],
                   'completion': cv['completion']},
            'neo': {'status': neo['status'], 'first_mismatch': neo['first_mismatch']},
            'equal_outcomes': cv['first_mismatch'] is None and neo['first_mismatch'] is None
            and cv['completion'] and cv['status'] == 'pass' and neo['status'] == 'pass'}
    (root / 'pair.json').write_text(json.dumps(pair, indent=2) + '\n')
    assert pair['equal_outcomes'], f'first mismatch or unsupported result: {root}'


if __name__ == '__main__' and sys.argv[1:2] == ['--cv-case']:
    cv_case(Path(sys.argv[2]))
