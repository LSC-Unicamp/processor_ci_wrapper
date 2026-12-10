"""One-shot, pinned ACT I-addi architectural-effect comparison for CV32E40S."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
TESTS = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
CORE = BENCH / 'cores/cv32e40s'
INTERNAL = BENCH / 'tools/wrappers/internal'
CONFIG = BENCH / 'config/cores/cv32e40s.json'
PACKAGE = TESTS / 'build/act4-cv32e40s/packages/I-addi-00.json'
FIRST_REPORT = ROOT / 'docs/p0a-cv32e40s-arch-differential-2026-12-10.json'
CORRECTED_REPORT = ROOT / 'docs/p0a-cv32e40s-arch-differential-corrected-2026-12-10.json'
FIRST_REPORT_SHA256 = '52b1a9ebe0bf47f9867515d59a63d023d0a449cc2c1f44f272e045a210861922'
OLD_PATH = 'overlay/cv32e40s/wrappers/cv32e40s.sv'
PINS = {
    'rv_bench_revision': 'bc479527debe00bee704f16a86b2ae739114adad',
    'core_revision': '9d9cae78b01a11458953133d1173c61933a2ba86',
    'config_sha256': 'a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8',
    'historical_wrapper_sha256': '94a9c545600a457515ffde1de363e211899ce08f241d5621146a3a8f39caed84',
    'store_response_wrapper_sha256': 'a2f5c65d16837c352d3afa9313c2234713ba7605c0a3f4e172445450c16c1b82',
    'reference_wrapper_sha256': 'e2e78b35e7a46cfce55f3d2a5c7d106a60ef4efe4f32a7c6e6f181fb8714b3b2',
    'act_package_sha256': '0b3d677cebd54bf713769a3483589a54300a36567c73f8ed4dbb43a4c1e2a4ec',
    'smoke_memory_sha256': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
    'memory_image_sha256': 'fad50ce401746303b90b24753f66530ad67d75e0417ae1911ddfee97eaa474fa',
    'verilator_version': 'Verilator 5.054 2026-11-01 rev v5.054',
    'verilator_executable_sha256': 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}
MARKER = b'data_rvalid_q <= data_mem_cyc && !data_mem_we && _data_mem_ack;'
REPAIRED = b'data_rvalid_q <= data_mem_cyc && _data_mem_ack;'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(path: Path, *args: str) -> bytes:
    return subprocess.check_output(['git', '-C', str(path), *args])


def verify_pins(actual: dict, expected: dict = PINS) -> None:
    missing = set(expected) - set(actual)
    drift = {key: (expected[key], actual.get(key)) for key in expected if actual.get(key) != expected[key]}
    if missing or drift:
        raise RuntimeError(f'pin drift: {drift}')


def first_difference(left: list[dict], right: list[dict]) -> dict | None:
    for index in range(max(len(left), len(right))):
        a = left[index] if index < len(left) else None
        b = right[index] if index < len(right) else None
        if a != b:
            return {'ordinal': index, 'subject': a, 'reference': b}
    return None


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f'harness marker count: {old!r}')
    return source.replace(old, new)


def preflight() -> tuple[dict, dict[str, bytes], bytes, str, str, int, int]:
    old = git(BENCH, 'show', f'cb4378a^:{OLD_PATH}')
    if old.count(MARKER) != 1 or old.count(b'.fencei_flush_ack_i  (0)') != 1:
        raise RuntimeError('historical repair markers drifted')
    b = old.replace(MARKER, REPAIRED)
    c = git(BENCH, 'show', f'{PINS["rv_bench_revision"]}:{OLD_PATH}')
    if REPAIRED not in c or b'.fencei_flush_ack_i  (1\'b1)' not in c:
        raise RuntimeError('reference repairs absent')
    verilator = shutil.which('verilator')
    if verilator is None:
        raise RuntimeError('Verilator unavailable')
    actual = {
        'rv_bench_revision': git(BENCH, 'rev-parse', 'HEAD').decode().strip(),
        'core_revision': git(CORE, 'rev-parse', 'HEAD').decode().strip(),
        'config_sha256': sha(CONFIG.read_bytes()),
        'historical_wrapper_sha256': sha(old),
        'store_response_wrapper_sha256': sha(b),
        'reference_wrapper_sha256': sha(c),
        'act_package_sha256': sha(PACKAGE.read_bytes()),
        'smoke_memory_sha256': sha((INTERNAL / 'memory.hex').read_bytes()),
        'verilator_version': subprocess.check_output([verilator, '--version'], text=True).strip(),
        'verilator_executable_sha256': sha(Path(verilator).resolve().read_bytes()),
    }
    sys.path.insert(0, str(TESTS / 'tools'))
    sys.path.insert(0, str(TESTS))
    from run_act4_cv32e40s_rtl import COHERENT_MEMORY, MAIN_CPP, MEMORY_BYTES
    from riscv_test_runner.core.package import initial_memory
    package = json.loads(PACKAGE.read_text())
    if (package['test_source'], package['test_id'], package['entry']) != ('ACT4', 'I-addi-00', 0):
        raise RuntimeError('ACT package identity drifted')
    memory = initial_memory(package, supported_isa={'rv32i', 'rv32im'})
    high = max(memory) + 1
    tohost = package['oracle']['address']
    if MEMORY_BYTES != 524288 or high > MEMORY_BYTES or tohost + 8 > MEMORY_BYTES:
        raise RuntimeError('ACT image bounds drifted')
    image = ''.join(f"{int.from_bytes(bytes(memory.get(addr + i, 0) for i in range(4)), 'little'):08x}\n"
                    for addr in range(0, MEMORY_BYTES, 4)).encode()
    actual['memory_image_sha256'] = sha(image)
    verify_pins(actual)
    reports = [json.loads((ROOT / f'docs/p0-cv32e40s-{name}-2026-12-10.json').read_text())
               for name in ('historical-pair', 'response-trace', 'fence-candidate', 'wb-differential')]
    for report in reports:
        for key in ('rv_bench_revision', 'core_revision', 'config_sha256', 'act_package_sha256'):
            if report['pins'][key] != PINS[key]:
                raise RuntimeError(f'saved report pin drift: {key}')
    if reports[3]['pins']['memory_image_sha256'] != PINS['memory_image_sha256']:
        raise RuntimeError('saved ACT image drifted')
    top_source = (INTERNAL / 'verification_top.sv').read_text()
    top = top_source.split('// Instância da primeira memória')
    if len(top) != 2:
        raise RuntimeError('coherent harness boundary drifted')
    top = top[0] + COHERENT_MEMORY + '\nendmodule\n'
    ports = '''output logic [31:0] data_in,
    output logic instr_req_mon, output logic [31:0] instr_addr_mon,
    output logic [31:0] core_pc_mon,
    output logic data_req_mon, output logic data_ack_mon, output logic data_rvalid_mon,
    output logic data_we_mon, output logic [31:0] data_addr_mon,
    output logic rf_we_mon, output logic [4:0] rf_addr_mon,
    output logic [31:0] rf_data_mon, output logic [31:0] wb_pc_mon,
    output logic [31:0] wb_instr_mon'''
    top = replace_once(top, 'output logic [31:0] data_in', ports)
    assigns = '''assign instr_req_mon = core_cyc && core_stb;
assign instr_addr_mon = core_addr;
assign core_pc_mon = ptop.Processor.pc_if;
assign data_req_mon = ptop.data_mem_cyc && ptop.data_mem_stb;
assign data_ack_mon = data_mem_ack;
assign data_rvalid_mon = ptop.data_rvalid_q;
assign data_we_mon = ptop.data_mem_we;
assign data_addr_mon = ptop.data_mem_addr;
assign rf_we_mon = ptop.Processor.rf_we_wb;
assign rf_addr_mon = ptop.Processor.rf_waddr_wb;
assign rf_data_mon = ptop.Processor.rf_wdata_wb;
assign wb_pc_mon = ptop.Processor.ex_wb_pipe.pc;
assign wb_instr_mon = ptop.Processor.ex_wb_pipe.instr.bus_resp.rdata;
endmodule'''
    top = replace_once(top, 'endmodule', assigns)
    cpp = MAIN_CPP.replace('TARGET_ADDR', str(tohost))
    cpp = replace_once(cpp, '    top.eval();', '''    if (top.clk && top.rst_n && top.rf_we_mon && top.rf_addr_mon != 0)
      std::printf("EFFECT:%d,%08X,%08X,x%u,%08X\\n", cycle, top.wb_pc_mon,
        top.wb_instr_mon, top.rf_addr_mon, top.rf_data_mon);
    if (top.clk && top.rst_n && top.data_req_mon && top.data_ack_mon)
      std::printf("BUS:%d,%d,%08X,%d\\n", cycle, top.data_we_mon,
        top.data_addr_mon, top.data_rvalid_mon);
    top.eval();''')
    return actual, {'A': old, 'B': b, 'C': c}, image, top, cpp, tohost, high


def parse_run(stdout: str) -> dict:
    effects, bus, final = [], [], None
    for line in stdout.splitlines():
        if line.startswith('EFFECT:'):
            cycle, pc, instr, reg, data = line[7:].split(',')
            effects.append({'cycle': int(cycle), 'pc': pc, 'instr': instr, 'register': reg, 'value': data})
        elif line.startswith('BUS:'):
            cycle, we, addr, rvalid = line[4:].split(',')
            bus.append({'cycle': int(cycle), 'write': int(we), 'address': addr, 'response_valid': int(rvalid)})
        elif line.startswith('0x'):
            addr, data, cycle = line.split(',')
            final = {'tohost_address': addr, 'tohost_value': data, 'cycle': int(cycle)}
    return {'register_effects': effects, 'accepted_bus_events': bus, 'final_state': final,
            'result_lines': [line for line in stdout.splitlines() if line.startswith(('RESULT:', 'CORE_PC='))]}


def guard_capture(mode: str, first: Path = FIRST_REPORT, corrected: Path = CORRECTED_REPORT) -> str:
    if mode != '--capture-corrected':
        raise RuntimeError('default capture refused; use --capture-corrected')
    if not first.is_file():
        raise RuntimeError('first report missing')
    first_hash = sha(first.read_bytes())
    if first_hash != FIRST_REPORT_SHA256:
        raise RuntimeError('first report hash drifted')
    if corrected.exists():
        raise RuntimeError('corrected report already exists')
    return first_hash


def write_new_report(report: dict, destination: Path) -> None:
    import tempfile
    fd, name = tempfile.mkstemp(prefix=destination.name + '.', suffix='.tmp', dir=destination.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(report, stream, indent=2)
            stream.write('\n')
        os.link(tmp, destination)
    finally:
        tmp.unlink(missing_ok=True)


def run(mode: str) -> int:
    first_hash = guard_capture(mode)
    result = {'schema': 'p0a-cv32e40s-arch-differential/v1', 'pins': PINS,
              'script_sha256': sha(Path(__file__).read_bytes()), 'status': 'unavailable',
              'first_report_sha256_before': first_hash,
              'variants': {}, 'retirement_stream': 'unavailable', 'p0_a': 'open', 'p1_c': 'open'}
    try:
        actual, wrappers, image, top, cpp, tohost, high = preflight()
        result.update(actual_pins=actual, pins_verified=True,
                      program={'image_sha256': sha(image), 'bytes': 524288,
                               'load_high_address': high, 'tohost_address': tohost,
                               'half_cycle_bound': 2000000},
                      monitor={'top_sha256': sha(top.encode()), 'cpp_sha256': sha(cpp.encode()),
                               'architectural_effect': 'nonzero register-file write enable sampled before rising-edge eval',
                               'retirement': 'unavailable: no wired RVFI retirement stream; WB valid alone is insufficient'})
        config = json.loads(CONFIG.read_text())
        files = [str(CORE / name) for name in (config.get('sim_files') or config['files'])]
        includes = [f'-I{CORE}'] + [f'-I{CORE / name}' for name in config['include_dirs']]
        with tempfile.TemporaryDirectory(prefix='p0-cv32e40s-arch-') as temp:
            module = types.ModuleType('core')
            module.__path__ = [str(BENCH / 'tools/wrappers/core')]
            module.BUILD_DIR = str(Path(temp) / 'build')
            module.INTERNAL_DIR = str(Path(temp) / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(BENCH / 'tools/wrappers'))
            from core import hdl_process
            base_capture = hdl_process._run_capture
            for label in ('C', 'A', 'B'):
                work = Path(temp) / label
                shutil.copytree(INTERNAL, work / 'internal')
                (work / 'internal/memory.hex').write_bytes(image)
                (work / 'internal/verification_top.sv').write_text(top)
                (work / 'internal/soc_main.cpp').write_text(cpp)
                wrapper = work / 'cv32e40s.sv'
                wrapper.write_bytes(wrappers[label])
                module.BUILD_DIR = hdl_process.BUILD_DIR = str(work / 'build')
                module.INTERNAL_DIR = hdl_process.INTERNAL_DIR = str(work / 'internal')
                variant = {'wrapper_sha256': sha(wrappers[label]), 'commands': [], 'status': 'not_run'}
                result['variants'][label] = variant

                def recorded(cmd, cwd, env=None, timeout=None):
                    if timeout != 120:
                        raise RuntimeError('command timeout drifted')
                    entry = {'argv': [str(part) for part in cmd], 'cwd': str(cwd), 'timeout_seconds': timeout}
                    variant['commands'].append(entry)
                    proc = base_capture(cmd, cwd, env=env, timeout=timeout)
                    entry['returncode'] = proc.returncode
                    entry['stdout_sha256'] = sha(proc.stdout.encode())
                    entry['stderr_sha256'] = sha(proc.stderr.encode())
                    if len(variant['commands']) == 2:
                        variant.update(parse_run(proc.stdout))
                    return proc

                hdl_process._run_capture = recorded
                hdl_process.EXPECTED_SIGNATURE = (tohost, 1)
                outcome = hdl_process.validate_wrapper_simulation(
                    'cv32e40s', files, includes, wrapper_path=wrapper, config_path=CONFIG,
                    second_memory=True, build_dir=work / 'build', simulation_cycles=2000000,
                    trace_all_transactions=True, timeout=120,
                    memory_file=work / 'internal/memory.hex')
                variant.update(status=outcome['status'], stage=outcome['stage'], reason=outcome['reason'][:1000])
                if len(variant['commands']) != 2 or any(c['returncode'] != 0 for c in variant['commands']):
                    result['status'] = 'unavailable'
                    result['reason'] = f'{label} compile/runtime failed; no further builds'
                    break
                if label == 'C' and not (variant.get('final_state') and
                    int(variant['final_state']['tohost_value'], 16) == 1):
                    result['status'] = 'unavailable'
                    result['reason'] = 'same-image C reference did not pass; A/B not run'
                    break
            else:
                c = result['variants']['C']
                result['first_differences'] = {
                    label: {'register_effect': first_difference(result['variants'][label]['register_effects'], c['register_effects']),
                            'accepted_bus': first_difference(result['variants'][label]['accepted_bus_events'], c['accepted_bus_events']),
                            'final_state': first_difference([result['variants'][label]['final_state']], [c['final_state']])}
                    for label in ('A', 'B')}
                result['status'] = 'captured'
                result['same_image_reference_passed'] = True
                result['first_architectural_retirement_divergence'] = 'unavailable'
                result['limits'] = ['Retirement PC/raw-instruction stream unavailable; register writes are real effects, but do not cover stores/CSR.',
                                    'One pinned ACT image and two historical wrapper defects only; P0-A and P1-C remain open.']
        post_actual, *_ = preflight()
        if post_actual != actual:
            raise RuntimeError('canonical input changed during capture')
        result['canonical_inputs_unchanged'] = True
    except Exception as exc:
        result['reason'] = f'{type(exc).__name__}: {exc}'
    result['first_report_sha256_after'] = sha(FIRST_REPORT.read_bytes())
    if result['first_report_sha256_after'] != first_hash:
        raise RuntimeError('first report changed during capture')
    write_new_report(result, CORRECTED_REPORT)
    return 0 if result['status'] == 'captured' else 1


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--capture-corrected']):
        raise SystemExit('usage: p0_cv32e40s_arch_differential.py [--capture-corrected]')
    raise SystemExit(run(sys.argv[1] if sys.argv[1:] else 'default'))
