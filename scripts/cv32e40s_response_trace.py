"""One disposable response-edge observation of the accepted historical CV32E40S ACT run."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
TESTS = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
CORE = BENCH / 'cores/cv32e40s'
CONFIG = BENCH / 'config/cores/cv32e40s.json'
PACKAGE = TESTS / 'build/act4-cv32e40s/packages/I-addi-00.json'
INTERNAL = BENCH / 'tools/wrappers/internal'
REPORT = HERE / 'docs/p0-cv32e40s-response-trace-2026-12-10.json'
PINS = {
    'rv_bench_revision': 'bc479527debe00bee704f16a86b2ae739114adad',
    'core_revision': '9d9cae78b01a11458953133d1173c61933a2ba86',
    'config_sha256': 'a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8',
    'historical_wrapper_sha256': '94a9c545600a457515ffde1de363e211899ce08f241d5621146a3a8f39caed84',
    'act_package_sha256': '0b3d677cebd54bf713769a3483589a54300a36567c73f8ed4dbb43a4c1e2a4ec',
    'smoke_memory_sha256': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
}

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def revision(path: Path) -> str:
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()

def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f'private monitor marker count changed: {old!r}')
    return source.replace(old, new)

def main() -> int:
    report = {
        'schema': 'p0-cv32e40s-response-trace/v1', 'pins': PINS,
        'executing_wrapper_repo_revision': None, 'accepted_smoke': 'pass (prior accepted report; not rerun)',
        'response_trace_status': 'unavailable', 'first_architecturally_failing_instruction': 'unknown',
        'remaining_criterion': 'Precise first architectural divergence and a second real signature-pass/RV32I-fail case remain open; curated P0-A breadth and P1-C directed/final-state acceptance remain open.',
        'commands': [],
    }
    code = 1
    try:
        report['executing_wrapper_repo_revision'] = revision(HERE)  # provenance, never a pin
        historical = subprocess.check_output(['git', '-C', str(BENCH), 'show', 'cb4378a^:overlay/cv32e40s/wrappers/cv32e40s.sv'])
        actual = {'rv_bench_revision': revision(BENCH), 'core_revision': revision(CORE),
                  'config_sha256': sha(CONFIG.read_bytes()), 'historical_wrapper_sha256': sha(historical),
                  'act_package_sha256': sha(PACKAGE.read_bytes()),
                  'smoke_memory_sha256': sha((INTERNAL / 'memory.hex').read_bytes())}
        report['actual_pins'] = actual
        mismatch = {k: {'expected': v, 'actual': actual[k]} for k, v in PINS.items() if actual[k] != v}
        if mismatch:
            raise RuntimeError(f'pinned input mismatch: {mismatch}')
        accepted = json.loads((HERE / 'docs/p0-cv32e40s-historical-pair-2026-12-10.json').read_text())
        if accepted['pins'] != PINS or accepted['signature']['status'] != 'pass' or accepted['pair_status'] != 'partial_failure_evidence':
            raise RuntimeError('accepted report pins or smoke status differ')
        verilator = shutil.which('verilator')
        if not verilator:
            raise RuntimeError('verilator unavailable')
        report['tool'] = {'version': subprocess.check_output([verilator, '--version'], text=True).strip(),
                          'executable': verilator, 'executable_sha256': sha(Path(verilator).resolve().read_bytes())}
        if report['tool']['version'] != accepted['tool']:
            raise RuntimeError('Verilator version differs from accepted capture')
        report['pins_verified'] = True
        sys.path.insert(0, str(TESTS / 'tools'))
        sys.path.insert(0, str(TESTS))
        from run_act4_cv32e40s_rtl import MAIN_CPP, MEMORY_BYTES
        from riscv_test_runner.core.package import initial_memory
        package = json.loads(PACKAGE.read_text())
        if (package['test_source'], package['test_id'], package['entry']) != ('ACT4', 'I-addi-00', 0):
            raise RuntimeError('unexpected ACT package metadata')
        memory = initial_memory(package, supported_isa={'rv32i', 'rv32im'})
        high = max(memory) + 1
        status_addr = package['oracle']['address']
        if high > MEMORY_BYTES or status_addr + 8 > MEMORY_BYTES:
            raise RuntimeError('ACT image exceeds pinned 512 KiB profile')
        image = ''.join(f"{int.from_bytes(bytes(memory.get(addr + offset, 0) for offset in range(4)), 'little'):08x}\n"
                        for addr in range(0, MEMORY_BYTES, 4)).encode()
        report['program'] = {'memory_image_sha256': sha(image), 'load_high_address': high,
                             'tohost_address': status_addr,
                             'memory_profile': 'two independent 524288-byte Memory instances, both initialized with ACT image'}
        if report['program']['memory_image_sha256'] != accepted['act_i_addi']['program']['memory_image_sha256']:
            raise RuntimeError('ACT image differs from accepted capture')
        with tempfile.TemporaryDirectory(prefix='p0-cv32e40s-response-') as temp:
            work = Path(temp)
            shutil.copytree(INTERNAL, work / 'internal')
            (work / 'internal/memory.hex').write_bytes(image)
            wrapper = work / 'cv32e40s.sv'
            wrapper.write_bytes(historical)
            if sha(wrapper.read_bytes()) != PINS['historical_wrapper_sha256']:
                raise RuntimeError('historical wrapper copy differs')
            top_path = work / 'internal/verification_top.sv'
            top = top_path.read_text()
            if top.count('.MEMORY_SIZE (4096)') != 2:
                raise RuntimeError('memory profile marker changed')
            top = top.replace('.MEMORY_SIZE (4096)', f'.MEMORY_SIZE ({MEMORY_BYTES})')
            top = replace_once(top, '.MEMORY_FILE ("")', '.MEMORY_FILE ("processor_ci_connector/internal/memory.hex")')
            top = replace_once(top, 'output logic [31:0] data_in',
                'output logic [31:0] data_in,\n    output logic instr_req_mon,\n    output logic [31:0] instr_addr_mon,\n'
                '    output logic [31:0] core_pc_mon,\n    output logic data_req_mon,\n    output logic data_gnt_mon,\n'
                '    output logic data_rvalid_mon,\n    output logic data_we_mon,\n    output logic [31:0] data_addr_mon,\n'
                '    output logic data_ack_mon')
            top = replace_once(top, 'endmodule',
                'assign instr_req_mon = core_cyc && core_stb;\nassign instr_addr_mon = core_addr;\n'
                'assign core_pc_mon = ptop.Processor.pc_if;\n'
                'assign data_req_mon = ptop.data_mem_cyc;\n'
                'assign data_gnt_mon = ptop._data_mem_ack;\n'
                'assign data_rvalid_mon = ptop.data_rvalid_q;\n'
                'assign data_we_mon = ptop.data_mem_we;\n'
                'assign data_addr_mon = ptop.data_mem_addr;\n'
                'assign data_ack_mon = data_mem_ack;\nendmodule')
            top_path.write_text(top)
            monitor = '''
    if (cycle >= 76 && cycle <= 88) std::printf("EDGE:%d,%s,clk=%d,pc=%08X,req=%d,gnt=%d,ack=%d,rvalid=%d,we=%d,addr=%08X\\n",
      cycle, "PRE", top.clk, top.core_pc_mon, top.data_req_mon, top.data_gnt_mon,
      top.data_ack_mon, top.data_rvalid_mon, top.data_we_mon, top.data_addr_mon);
'''
            post = monitor.replace('"PRE"', '"POST"')
            cpp = MAIN_CPP.replace('TARGET_ADDR', str(status_addr))
            cpp = replace_once(cpp, '    top.eval();', monitor + '    top.eval();' + post)
            (work / 'internal/soc_main.cpp').write_text(cpp)
            report['disposable_monitor'] = {'top_sha256': sha(top.encode()), 'cpp_sha256': sha(cpp.encode()),
                'sampling': 'PRE before top.eval and POST after top.eval, C++ half-cycles 76..88; rising edges are even half-cycles'}
            module = types.ModuleType('core')
            module.__path__ = [str(BENCH / 'tools/wrappers/core')]
            module.BUILD_DIR = str(work / 'build')
            module.INTERNAL_DIR = str(work / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(BENCH / 'tools/wrappers'))
            from core import hdl_process
            original = hdl_process._run_capture
            def recorded(cmd, cwd, env=None, timeout=None):
                entry = {'argv': [str(part) for part in cmd], 'cwd': str(cwd), 'timeout_seconds': timeout}
                report['commands'].append(entry)
                proc = original(cmd, cwd, env=env, timeout=timeout)
                entry['returncode'] = proc.returncode
                return proc
            hdl_process._run_capture = recorded
            hdl_process.EXPECTED_SIGNATURE = (status_addr, 1)
            config = json.loads(CONFIG.read_text())
            files = [str(CORE / name) for name in (config.get('sim_files') or config['files'])]
            includes = [f'-I{CORE}'] + [f'-I{CORE / name}' for name in config['include_dirs']]
            result = hdl_process.validate_wrapper_simulation(
                'cv32e40s', files, includes, wrapper_path=wrapper, config_path=CONFIG,
                second_memory=True, build_dir=work / 'build', simulation_cycles=2000000,
                trace_all_transactions=True, timeout=300, memory_file=work / 'internal/memory.hex')
            report['run'] = {key: result[key] for key in ('status', 'stage', 'reason', 'stdout_tail', 'stderr_tail')}
            if len(report['commands']) != 2 or any(item['returncode'] != 0 for item in report['commands']):
                raise RuntimeError('compile or runtime command failed')
            if result['status'] not in ('signature_missing', 'pass'):
                raise RuntimeError(f"unexpected validator status: {result['status']}")
            lines = result['stdout_tail'].splitlines()
            trace = [line for line in lines if line.startswith('EDGE:')]
            report['ordered_edge_trace'] = trace
            required = {
                'EDGE:80,POST': ('req=1', 'gnt=1', 'ack=1', 'rvalid=0', 'we=1', 'addr=00008360'),
                'EDGE:82,PRE': ('req=1', 'gnt=1', 'ack=1', 'rvalid=0', 'we=1', 'addr=00008360'),
                'EDGE:82,POST': ('req=0', 'gnt=0', 'ack=0', 'rvalid=0'),
            }
            selected = {prefix: next((line for line in trace if line.startswith(prefix + ',')), None)
                        for prefix in required}
            if len(trace) != 26 or any(line is None or not all(field in line for field in required[prefix])
                                       for prefix, line in selected.items()):
                report['response_trace_status'] = 'unavailable'
                report['observation_limit'] = 'Expected first-store edge samples were absent or differed; inspect ordered trace.'
            else:
                report['response_trace_status'] = 'response_trace_backed_partial_evidence'
                report['observation'] = ('At half-cycle 80 POST the first observed store request at 0x00008360 has '
                    'grant=1 and memory ACK=1 with core-facing response-valid=0. At the following rising edge '
                    '(82 PRE to POST), response-valid stays 0. The pinned wrapper write gate agrees with these '
                    'observations; the exact first architectural divergence remains unknown.')
            code = 0
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        REPORT.write_text(json.dumps(report, indent=2) + '\n')
    return code

if __name__ == '__main__':
    raise SystemExit(main())
