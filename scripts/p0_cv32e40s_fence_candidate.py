"""Capture the pinned write-response-only CV32E40S historical defect variant."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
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
REPORT = HERE / 'docs/p0-cv32e40s-fence-candidate-2026-12-10.json'
PINS = {
    'rv_bench_revision': 'bc479527debe00bee704f16a86b2ae739114adad',
    'core_revision': '9d9cae78b01a11458953133d1173c61933a2ba86',
    'config_sha256': 'a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8',
    'historical_wrapper_sha256': '94a9c545600a457515ffde1de363e211899ce08f241d5621146a3a8f39caed84',
    'candidate_wrapper_sha256': 'a2f5c65d16837c352d3afa9313c2234713ba7605c0a3f4e172445450c16c1b82',
    'act_package_sha256': '0b3d677cebd54bf713769a3483589a54300a36567c73f8ed4dbb43a4c1e2a4ec',
    'smoke_memory_sha256': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def revision(path: Path) -> str:
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f'private harness marker count changed: {old!r}')
    return source.replace(old, new)


def main() -> int:
    report = {
        'schema': 'p0-cv32e40s-fence-candidate/v1', 'pins': PINS,
        'executing_wrapper_repo_revision': revision(HERE),
        'smoke': {'status': 'not_run'}, 'act_i_addi': {'status': 'not_run'},
        'candidate_status': 'unavailable',
        'first_architecturally_failing_instruction': 'unknown',
        'original_wrapper_case': 'docs/p0-cv32e40s-historical-pair-2026-12-10.json and docs/p0-cv32e40s-response-trace-2026-12-10.json; separate prior evidence',
        'remaining_criterion': 'Determine the first architectural divergence; curate representative P0-A integrations and complete P1-C directed workloads, response/final-state gates, and two distinct qualified real failures. No M1 or Phase 0 closure.',
    }
    code = 1
    try:
        historical = subprocess.check_output(['git', '-C', str(BENCH), 'show', 'cb4378a^:overlay/cv32e40s/wrappers/cv32e40s.sv'])
        actual = {
            'rv_bench_revision': revision(BENCH), 'core_revision': revision(CORE),
            'config_sha256': sha(CONFIG.read_bytes()),
            'historical_wrapper_sha256': sha(historical),
            'act_package_sha256': sha(PACKAGE.read_bytes()),
            'smoke_memory_sha256': sha((INTERNAL / 'memory.hex').read_bytes()),
        }
        report['actual_pins'] = actual
        mismatch = {key: {'expected': val, 'actual': actual[key]}
                    for key, val in PINS.items() if key in actual and actual[key] != val}
        if mismatch:
            raise RuntimeError(f'pinned input mismatch: {mismatch}')
        old = b'data_rvalid_q <= data_mem_cyc && !data_mem_we && _data_mem_ack;'
        new = b'data_rvalid_q <= data_mem_cyc && _data_mem_ack;'
        if historical.count(old) != 1 or historical.count(b'.fencei_flush_ack_i  (0)') != 1:
            raise RuntimeError('historical wrapper mutation markers changed')
        candidate = historical.replace(old, new)
        if sha(candidate) != PINS['candidate_wrapper_sha256']:
            raise RuntimeError(f'candidate wrapper digest mismatch: {sha(candidate)}')
        report['candidate_mutation'] = {'old': old.decode(), 'new': new.decode(),
                                        'occurrences': 1, 'fencei_flush_ack_i': '0'}
        verilator = shutil.which('verilator')
        if not verilator:
            raise RuntimeError('Verilator unavailable')
        report['tool'] = {'version': subprocess.check_output([verilator, '--version'], text=True).strip(),
                          'executable': verilator, 'executable_sha256': sha(Path(verilator).resolve().read_bytes())}
        accepted = json.loads((HERE / 'docs/p0-cv32e40s-historical-pair-2026-12-10.json').read_text())
        if report['tool']['version'] != accepted['tool']:
            raise RuntimeError('Verilator version differs from accepted historical capture')
        report['pins_verified'] = True
        with tempfile.TemporaryDirectory(prefix='p0-cv32e40s-fence-') as temp:
            work = Path(temp)
            shutil.copytree(INTERNAL, work / 'internal')
            wrapper = work / 'cv32e40s.sv'
            wrapper.write_bytes(candidate)
            if sha(wrapper.read_bytes()) != PINS['candidate_wrapper_sha256']:
                raise RuntimeError('staged wrapper copy digest mismatch')
            module = types.ModuleType('core')
            module.__path__ = [str(BENCH / 'tools/wrappers/core')]
            module.BUILD_DIR = str(work / 'build')
            module.INTERNAL_DIR = str(work / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(BENCH / 'tools/wrappers'))
            from core import hdl_process
            commands = []
            original = hdl_process._run_capture

            def recorded(cmd, cwd, env=None, timeout=None):
                if timeout is None or timeout > 300:
                    raise RuntimeError('command timeout exceeds 300 seconds')
                entry = {'argv': [str(x) for x in cmd], 'cwd': str(cwd), 'timeout_seconds': timeout}
                commands.append(entry)
                start = time.monotonic()
                proc = original(cmd, cwd, env=env, timeout=timeout)
                entry.update({'returncode': proc.returncode, 'elapsed_seconds': round(time.monotonic() - start, 3)})
                return proc

            hdl_process._run_capture = recorded
            config = json.loads(CONFIG.read_text())
            files = [str(CORE / name) for name in (config.get('sim_files') or config['files'])]
            includes = [f'-I{CORE}'] + [f'-I{CORE / name}' for name in config['include_dirs']]

            def run(cycles: int, image: Path | None = None):
                commands.clear()
                result = hdl_process.validate_wrapper_simulation(
                    'cv32e40s', files, includes, wrapper_path=wrapper, config_path=CONFIG,
                    second_memory=True, build_dir=work / 'build', simulation_cycles=cycles,
                    trace_all_transactions=True, timeout=300, memory_file=image)
                return {**{k: result[k] for k in ('status', 'stage', 'reason', 'stdout_tail', 'stderr_tail')},
                        'commands': list(commands), 'runtime_half_cycle_budget': cycles}

            smoke = run(4000)
            report['smoke'] = smoke
            report['smoke_program'] = {'sha256': sha((work / 'internal/memory.hex').read_bytes()),
                'memory_profile': 'RV-Bench two independent 4096-byte Memory instances; instruction image in first, empty second',
                'expected_signature': '0x0000003C,0x00000005'}
            if (smoke['status'] != 'pass' or len(smoke['commands']) != 2
                    or any(c['returncode'] != 0 for c in smoke['commands'])):
                report['candidate_status'] = 'unavailable_smoke_failed'
                code = 1 if smoke['status'] in ('compile_error', 'build_error', 'runtime_error', 'timeout') else 0
                return code

            sys.path.insert(0, str(TESTS / 'tools'))
            sys.path.insert(0, str(TESTS))
            from run_act4_cv32e40s_rtl import COHERENT_MEMORY, MAIN_CPP, MEMORY_BYTES
            from riscv_test_runner.core.package import initial_memory, outcome
            package = json.loads(PACKAGE.read_text())
            if (package['test_source'], package['test_id'], package['entry']) != ('ACT4', 'I-addi-00', 0):
                raise RuntimeError('ACT package metadata changed')
            memory = initial_memory(package, supported_isa={'rv32i', 'rv32im'})
            high = max(memory) + 1
            status_addr = package['oracle']['address']
            if high > MEMORY_BYTES or status_addr + 8 > MEMORY_BYTES:
                raise RuntimeError('ACT image exceeds 512 KiB coherent profile')
            image = ''.join(f"{int.from_bytes(bytes(memory.get(addr + i, 0) for i in range(4)), 'little'):08x}\n"
                            for addr in range(0, MEMORY_BYTES, 4)).encode()
            image_path = work / 'internal/memory.hex'
            image_path.write_bytes(image)
            top_path = work / 'internal/verification_top.sv'
            top = top_path.read_text()
            marker = '// Instância da primeira memória'
            if top.count(marker) != 1:
                raise RuntimeError('coherent harness marker changed')
            top = top.split(marker)[0] + COHERENT_MEMORY + '\nendmodule\n'
            top = replace_once(top, 'output logic [31:0] data_in',
                'output logic [31:0] data_in,\n    output logic instr_req_mon,\n'
                '    output logic [31:0] instr_addr_mon,\n    output logic [31:0] core_pc_mon,\n'
                '    output logic fence_req_mon,\n    output logic fence_ack_mon,\n'
                '    output logic data_req_mon,\n    output logic data_gnt_mon,\n'
                '    output logic data_rvalid_mon,\n    output logic data_we_mon,\n'
                '    output logic [31:0] data_addr_mon,\n    output logic data_ack_mon')
            top = replace_once(top, 'endmodule',
                'assign instr_req_mon = core_cyc && core_stb;\n'
                'assign instr_addr_mon = core_addr;\n'
                'assign core_pc_mon = ptop.Processor.pc_if;\n'
                'assign fence_req_mon = ptop.Processor.fencei_flush_req_o;\n'
                "assign fence_ack_mon = 1'b0;\n"
                'assign data_req_mon = ptop.data_mem_cyc;\n'
                'assign data_gnt_mon = ptop._data_mem_ack;\n'
                'assign data_rvalid_mon = ptop.data_rvalid_q;\n'
                'assign data_we_mon = ptop.data_mem_we;\n'
                'assign data_addr_mon = ptop.data_mem_addr;\n'
                'assign data_ack_mon = data_mem_ack;\nendmodule')
            top_path.write_text(top)
            cpp = MAIN_CPP.replace('TARGET_ADDR', str(status_addr))
            probe = r'''
    if (top.rst_n && !first_fence_seen && top.fence_req_mon) {
      first_fence_seen = true;
      std::printf("FIRST_FENCE:%d\n", cycle);
      for (unsigned j = 0; j < edge_count && j < 8; ++j)
        std::puts(edges[(edge_count - (j + 1)) % 8]);
    }
    if (top.rst_n && (first_fence_seen && cycle <= first_fence_cycle + 12))
      std::printf("EDGE:%d,POST,clk=%d,pc=%08X,if_req=%d,if_addr=%08X,data_req=%d,gnt=%d,ack=%d,rvalid=%d,we=%d,data_addr=%08X,fence_req=%d,fence_ack=%d\n",
        cycle, top.clk, top.core_pc_mon, top.instr_req_mon, top.instr_addr_mon,
        top.data_req_mon, top.data_gnt_mon, top.data_ack_mon, top.data_rvalid_mon,
        top.data_we_mon, top.data_addr_mon, top.fence_req_mon, top.fence_ack_mon);
    if (top.rst_n) {
      std::snprintf(edges[edge_count % 8], sizeof(edges[0]),
        "EDGE:%d,POST,clk=%d,pc=%08X,if_req=%d,if_addr=%08X,data_req=%d,gnt=%d,ack=%d,rvalid=%d,we=%d,data_addr=%08X,fence_req=%d,fence_ack=%d",
        cycle, top.clk, top.core_pc_mon, top.instr_req_mon, top.instr_addr_mon,
        top.data_req_mon, top.data_gnt_mon, top.data_ack_mon, top.data_rvalid_mon,
        top.data_we_mon, top.data_addr_mon, top.fence_req_mon, top.fence_ack_mon);
      ++edge_count;
    }
'''
            cpp = replace_once(cpp, '  for (int cycle = 0;',
                '  bool first_fence_seen = false;\n  int first_fence_cycle = -1;\n'
                '  char edges[8][256] = {};\n  unsigned edge_count = 0;\n'
                '  for (int cycle = 0;')
            cpp = replace_once(cpp, '    top.eval();',
                '    top.eval();\n' + probe.replace('first_fence_seen = true;',
                   'first_fence_seen = true; first_fence_cycle = cycle;'))
            cpp_path = work / 'internal/soc_main.cpp'
            cpp_path.write_text(cpp)
            report['act_program'] = {'package_sha256': sha(PACKAGE.read_bytes()),
                'memory_image_sha256': sha(image), 'load_high_address': high,
                'memory_profile': 'one shared instruction/data image, 524288 bytes',
                'tohost_address': status_addr, 'tohost_expected': 1}
            report['private_harness'] = {'top_sha256': sha(top.encode()), 'cpp_sha256': sha(cpp.encode()),
                'coherent_memory_source_sha256': sha(COHERENT_MEMORY.encode()),
                'sampling': 'POST top.eval on each C++ half-cycle; eight prior samples and twelve following first fence request'}
            hdl_process.EXPECTED_SIGNATURE = (status_addr, 1)
            act = run(2000000, image_path)
            report['act_i_addi'] = act
            if len(act['commands']) != 2 or any(c['returncode'] != 0 for c in act['commands']):
                raise RuntimeError('ACT compile or runtime command failed')
            observed = None
            for line in act['stdout_tail'].splitlines():
                fields = line.split(',')
                if len(fields) == 3 and fields[0] == f'0x{status_addr:08X}':
                    observed = int(fields[1], 16)
            act['tohost_observed'] = observed
            act['classified_outcome'] = 'INCONCLUSIVE'
            if observed is not None:
                observed_memory = dict(memory)
                for i, byte in enumerate(observed.to_bytes(4, 'little')):
                    observed_memory[status_addr + i] = byte
                act['classified_outcome'] = outcome(package, observed_memory, stopped=True)
            lines = act['stdout_tail'].splitlines()
            act['first_fence_marker'] = next((line for line in lines if line.startswith('FIRST_FENCE:')), None)
            act['first_fence_edge_trace'] = [line for line in lines if line.startswith('EDGE:')]
            if act['first_fence_marker'] and act['first_fence_edge_trace']:
                act['first_fence_edge_trace'].sort(key=lambda line: int(line.split(':', 1)[1].split(',', 1)[0]))
                first_cycle = int(act['first_fence_marker'].split(':', 1)[1])
                first_edge = next((line for line in act['first_fence_edge_trace']
                                   if line.startswith(f'EDGE:{first_cycle},')), None)
                later_edges = [line for line in act['first_fence_edge_trace']
                               if int(line.split(':', 1)[1].split(',', 1)[0]) > first_cycle]
                if (first_edge and 'fence_req=1,fence_ack=0' in first_edge
                        and 'if_req=0' in first_edge
                        and later_edges and all('fence_req=1,fence_ack=0' in line and 'if_req=0' in line
                                                for line in later_edges)):
                    act['first_control_observation'] = (
                        f'At C++ half-cycle {first_cycle} POST the first observed fence.i flush request '
                        'is asserted, core-facing fence ACK is tied low, and instruction request is '
                        'deasserted. The following sampled edges retain request=1, ACK=0 and '
                        'instruction request=0. This is a control-level stall observation, not an '
                        'identified first architectural failure.')
                else:
                    act['first_control_observation'] = 'unavailable: sampled first fence control edges did not meet expected pattern'
                report['candidate_status'] = ('signature_pass_act_fail_fence_trace_partial'
                    if act['first_control_observation'].startswith('At ') and
                    (act['status'] != 'pass' or observed != 1) else
                    'signature_pass_act_pass' if act['status'] == 'pass' and observed == 1 else
                    'first_control_divergence_unavailable')
            else:
                report['candidate_status'] = 'first_control_divergence_unavailable'
            code = 0
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        report['candidate_status'] = 'unavailable_error'
    finally:
        REPORT.write_text(json.dumps(report, indent=2) + '\n')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
