"""One opt-in, package-style directed CV32E40S/NEORV32 wrapper probe."""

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
PACKAGE_PATH = ROOT / 'tests/fixtures/wrapper_directed_load_store.json'
PACKAGE = json.loads(PACKAGE_PATH.read_text())
PROGRAM = tuple(int.from_bytes(bytes.fromhex(PACKAGE['segments'][0]['hex'])[i:i + 4], 'little')
                for i in range(0, PACKAGE['segments'][0]['file_size'], 4))
VALUE = PACKAGE['completion']['value']
DATA_EVENTS = tuple((row['kind'], row['address'], row['value'])
                    for row in PACKAGE['oracle']['events'])
CV_CORE = BENCH / 'cores/cv32e40s'
CV_CONFIG = BENCH / 'config/cores/cv32e40s.json'
CV_WRAPPER = BENCH / 'overlay/cv32e40s/wrappers/cv32e40s.sv'
CV_INTERNAL = BENCH / 'tools/wrappers/internal'
CV_PINS = {
    CV_CONFIG: 'a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8',
    CV_WRAPPER: 'a956e7efae78fbc3b01716d5e10f610453136d50b512b73fa6c2f06ff3d17a20',
    CV_INTERNAL / 'verification_top.sv': 'aadb98e68efb732d3f794ce5b9786d25599509e1e187497e81bcb4b97a4c374b',
}
COHERENT_MEMORY = r'''
  logic [31:0] shared_words [0:1023];
  initial $readmemh("processor_ci_connector/internal/memory.hex", shared_words);
  assign core_data_in = (core_cyc && core_stb && !core_we) ? shared_words[core_addr[11:2]] : 32'b0;
  assign core_ack = core_cyc && core_stb;
  assign data_mem_data_in = (data_mem_cyc && data_mem_stb && !data_mem_we) ?
      shared_words[data_mem_addr[11:2]] : 32'b0;
  assign data_mem_ack = data_mem_cyc && data_mem_stb;
  always_ff @(posedge clk) begin
    if (data_mem_cyc && data_mem_stb && data_mem_we) begin
      if (data_mem_sel[0]) shared_words[data_mem_addr[11:2]][7:0] <= data_mem_data_out[7:0];
      if (data_mem_sel[1]) shared_words[data_mem_addr[11:2]][15:8] <= data_mem_data_out[15:8];
      if (data_mem_sel[2]) shared_words[data_mem_addr[11:2]][23:16] <= data_mem_data_out[23:16];
      if (data_mem_sel[3]) shared_words[data_mem_addr[11:2]][31:24] <= data_mem_data_out[31:24];
    end
  end
'''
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
        std::printf("WRAPPER_EVENT:%d,%08X,%08X,%d\n", kind, top.addr, value, cycle);
        last_kind = kind; last_addr = top.addr; last_value = value;
      }
      if (kind && top.addr == 0x3C) {
        std::printf("WRAPPER_COMPLETE:%08X\n", value);
        std::printf("0x%08X,0x%08X,%d\n", top.addr, value, cycle);
        return 0;
      }
    }
  }
  std::puts("WRAPPER_TIMEOUT");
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
    """Run the explicit five-word package against the selected real wrapper."""
    root.mkdir(parents=True)
    record = {'case': 'CV32E40S-SV', 'status': 'unsupported', 'calls': [],
              'resource_gate': resource_gate()}
    (root / 'checkpoint.json').write_text(json.dumps(record, indent=2))
    assert PACKAGE['test_source'] == 'wrapper_directed'
    assert PACKAGE['isa'] == 'rv32i' and PACKAGE['entry'] == 0
    assert PACKAGE['completion']['type'] == 'bus_write'
    for path, digest in CV_PINS.items():
        assert path.is_file() and not path.is_symlink() and sha(path) == digest
    assert subprocess.check_output(['git', '-C', str(CV_CORE), 'rev-parse', 'HEAD'],
                                   text=True).strip() == '9d9cae78b01a11458953133d1173c61933a2ba86'
    record['pins'] = {str(path): digest for path, digest in CV_PINS.items()}
    record['package_sha256'] = sha(PACKAGE_PATH)
    record['wrapper_sha256'] = sha(CV_WRAPPER)

    internal = root / 'internal'
    shutil.copytree(CV_INTERNAL, internal)
    image = [0] * 1024
    for segment in PACKAGE['segments']:
        raw = bytes.fromhex(segment['hex'])
        assert segment['address'] % 4 == 0
        assert len(raw) == segment['file_size'] == segment['memory_size']
        assert len(raw) % 4 == 0
        for offset in range(0, len(raw), 4):
            image[(segment['address'] + offset) // 4] = int.from_bytes(raw[offset:offset + 4], 'little')
    memory_file = internal / 'memory.hex'
    memory_file.write_text(''.join(f'{word:08x}\n' for word in image))
    top_source = (CV_INTERNAL / 'verification_top.sv').read_text()
    marker = '// Instância da primeira memória'
    assert top_source.count(marker) == 1
    top = top_source.split(marker, 1)[0] + COHERENT_MEMORY + '\nendmodule\n'
    (internal / 'verification_top.sv').write_text(top)
    (internal / 'soc_main.cpp').write_text(CV_CPP)
    record['image_sha256'] = sha(memory_file)
    record['top_sha256'] = sha(internal / 'verification_top.sv')
    record['cpp_sha256'] = sha(internal / 'soc_main.cpp')
    wrapper = root / 'cv32e40s.sv'
    wrapper.write_bytes(CV_WRAPPER.read_bytes())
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

    config = json.loads(CV_CONFIG.read_text())
    files = [str(CV_CORE / name) for name in (config.get('sim_files') or config['files'])]
    includes = [f'-I{CV_CORE}'] + [f'-I{CV_CORE / name}' for name in config['include_dirs']]
    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
            mock.patch.object(hdl_process, 'INTERNAL_DIR', str(internal)):
        outcome = hdl_process.validate_wrapper_simulation(
            'cv32e40s', files, includes, wrapper_path=wrapper,
            config_path=CV_CONFIG, second_memory=True, build_dir=root / 'build',
            simulation_cycles=4000, timeout=120, memory_file=memory_file,
        )
    stdout = (root / f'call-{len(record["calls"])}.stdout').read_text() if record['calls'] else ''
    events = []
    for line in stdout.splitlines():
        if line.startswith('WRAPPER_EVENT:'):
            kind, addr, value, cycle = line.split(':', 1)[1].split(',')
            events.append({'kind': 'write' if kind == '1' else 'read',
                           'address': int(addr, 16), 'value': int(value, 16),
                           'cycle': int(cycle)})
    record.update(status=outcome['status'], stage=outcome['stage'],
                  reason=outcome['reason'], events=events,
                  first_mismatch=mismatch(events),
                  completion='WRAPPER_COMPLETE:00000005' in stdout,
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
    assert PACKAGE['schema_version'] == 1
    assert PACKAGE['test_source'] == 'wrapper_directed'
    assert PACKAGE['assembly_source'] == 'tests/fixtures/wrapper_directed_load_store.S'
    assert (ROOT / PACKAGE['assembly_source']).is_file()
    assert PACKAGE['oracle']['type'] == 'ordered_bus_events'
    assert PACKAGE['segments'][0]['address'] == 0
    assert PACKAGE['segments'][1]['address'] == 0x100
    assert bytes.fromhex(PACKAGE['segments'][1]['hex']) == VALUE.to_bytes(4, 'little')
    assert PACKAGE['completion'] == {
        'type': 'bus_write', 'address': 60, 'value': 5, 'max_cycles': 4000}
    assert PROGRAM == (0x10000093, 0x0000A103, 0x0020A223, 0x02202E23, 0x0000006F)
    assert mismatch([{'kind': kind, 'address': addr, 'value': value}
                     for kind, addr, value in DATA_EVENTS]) is None
    assert mismatch([{'kind': 'read', 'address': 0x100, 'value': 6}]) == {
        'index': 0, 'expected': DATA_EVENTS[0], 'observed': ('read', 0x100, 6)}


@pytest.mark.skipif(not any(os.environ.get(name) == '1' for name in
                           ('RUN_WRAPPER_DIRECTED_REAL_CORES', 'RUN_P1D_REAL_CORE_PAIR')),
                    reason='requires exclusive Wrapper simulator slot')
def test_real_core_pair(tmp_path: Path):
    root = Path(os.environ.get('WRAPPER_DIRECTED_ROOT',
                               os.environ.get('P1D_PAIR_ROOT', tmp_path)))
    root.mkdir(parents=True, exist_ok=True)
    gate = resource_gate()
    subprocess.run([sys.executable, str(Path(__file__)), '--cv-case', str(root / 'cv')],
                   cwd=ROOT, capture_output=True, text=True, timeout=240, check=True)
    cv = json.loads((root / 'cv/checkpoint.json').read_text())
    neo = neo_case(root / 'neo')
    pair = {'schema': 'wrapper-directed-real-core-pair/v1',
            'resource_gate': gate, 'package_sha256': sha(PACKAGE_PATH),
            'program': [f'{word:08x}' for word in PROGRAM],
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
