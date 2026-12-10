"""Bounded, disposable WB/response differential for the pinned ACT I-addi case."""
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
ROOT = Path(__file__).resolve().parents[1]
BENCH = Path('/home/gabcro/Code/Processor_CI/RV-Bench')
TESTS = Path('/home/gabcro/Code/Processor_CI/processor_ci_tests')
CORE = BENCH / 'cores/cv32e40s'
CONFIG = BENCH / 'config/cores/cv32e40s.json'
PACKAGE = TESTS / 'build/act4-cv32e40s/packages/I-addi-00.json'
INTERNAL = BENCH / 'tools/wrappers/internal'
REPORT = ROOT / 'docs/p0-cv32e40s-wb-differential-2026-12-10.json'
PINS = {
    'rv_bench_revision': 'bc479527debe00bee704f16a86b2ae739114adad',
    'core_revision': '9d9cae78b01a11458953133d1173c61933a2ba86',
    'config_sha256': 'a494b346757a8834116ec4548cc584734f462cbf8d72202b780000f569c799d8',
    'historical_wrapper_sha256': '94a9c545600a457515ffde1de363e211899ce08f241d5621146a3a8f39caed84',
    'candidate_wrapper_sha256': 'a2f5c65d16837c352d3afa9313c2234713ba7605c0a3f4e172445450c16c1b82',
    'act_package_sha256': '0b3d677cebd54bf713769a3483589a54300a36567c73f8ed4dbb43a4c1e2a4ec',
    'smoke_memory_sha256': '5adad510333a71b8b538f440db4f082579a40e8b06e678910994e4571344d5ec',
    'memory_image_sha256': 'fad50ce401746303b90b24753f66530ad67d75e0417ae1911ddfee97eaa474fa',
    'verilator_version': 'Verilator 5.054 2026-11-01 rev v5.054',
    'verilator_executable_sha256': 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def revision(path: Path) -> str:
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise RuntimeError(f'private harness marker count {source.count(old)}: {old!r}')
    return source.replace(old, new)


MON_PORTS = '''output logic [31:0] data_in,
    output logic instr_req_mon,
    output logic [31:0] instr_addr_mon,
    output logic [31:0] core_pc_mon,
    output logic data_req_mon, output logic data_ack_mon,
    output logic data_rvalid_mon, output logic data_we_mon,
    output logic [31:0] data_addr_mon,
    output logic wb_instr_valid_mon, output logic wb_valid_mon,
    output logic wb_stall_mon, output logic wb_lsu_mon,
    output logic [31:0] wb_pc_mon, output logic [31:0] wb_instr_mon'''
MON_ASSIGN = '''assign instr_req_mon = core_cyc && core_stb;
assign instr_addr_mon = core_addr;
assign core_pc_mon = ptop.Processor.pc_if;
assign data_req_mon = ptop.data_mem_cyc;
assign data_ack_mon = data_mem_ack;
assign data_rvalid_mon = ptop.data_rvalid_q;
assign data_we_mon = ptop.data_mem_we;
assign data_addr_mon = ptop.data_mem_addr;
assign wb_instr_valid_mon = ptop.Processor.ex_wb_pipe.instr_valid;
assign wb_valid_mon = ptop.Processor.wb_valid;
assign wb_stall_mon = ptop.Processor.data_stall_wb;
assign wb_lsu_mon = ptop.Processor.ex_wb_pipe.lsu_en;
assign wb_pc_mon = ptop.Processor.ex_wb_pipe.pc;
assign wb_instr_mon = ptop.Processor.ex_wb_pipe.instr.bus_resp.rdata;
endmodule'''

# Each half-cycle has PRE (before eval) and POST (after eval). Retain a small
# ring before the first observed rising-edge store, then twelve full clocks.
MON_CPP = r'''
  char ring[16][280] = {};
  unsigned ring_count = 0;
  int first_store = -1;
  auto sample = [&](int cycle, const char *phase) {
    char line[280];
    std::snprintf(line, sizeof(line),
      "WB:%d,%s,clk=%d,req=%d,ack=%d,rvalid=%d,we=%d,addr=%08X,iv=%d,wv=%d,stall=%d,lsu=%d,pc=%08X,instr=%08X",
      cycle, phase, (int)top.clk, (int)top.data_req_mon, (int)top.data_ack_mon,
      (int)top.data_rvalid_mon, (int)top.data_we_mon, top.data_addr_mon,
      (int)top.wb_instr_valid_mon, (int)top.wb_valid_mon, (int)top.wb_stall_mon,
      (int)top.wb_lsu_mon, top.wb_pc_mon, top.wb_instr_mon);
    if (first_store >= 0 && cycle <= first_store + 24) std::puts(line);
    if (first_store < 0) {
      std::snprintf(ring[ring_count % 16], sizeof(ring[0]), "%s", line);
      ++ring_count;
      if (top.rst_n && top.clk && phase[1] == 'O' &&
          top.data_req_mon && top.data_ack_mon && top.data_we_mon) {
        first_store = cycle;
        std::printf("FIRST_STORE:%d\n", cycle);
        unsigned n = ring_count < 16 ? ring_count : 16;
        for (unsigned j = 0; j < n; ++j)
          std::puts(ring[(ring_count - n + j) % 16]);
      }
    }
  };
'''


def parse_sample(line: str) -> dict:
    head, *fields = line.split(',')
    sample = {'half_cycle': int(head.split(':')[1]), 'phase': fields.pop(0)}
    for field in fields:
        key, value = field.split('=')
        sample[key] = value if key in ('addr', 'pc', 'instr') else int(value)
    return sample


def main() -> int:
    report = {'schema': 'p0-cv32e40s-wb-differential/v1', 'pins': PINS,
              'script_sha256': sha(Path(__file__).read_bytes()), 'pins_verified': False,
              'variants': {}, 'first_difference': None, 'first_affected_operation': 'unavailable',
              'p0_a': 'open', 'p1_c': 'open',
              'limits': ['One ACT I-addi workload and two wrapper variants only; no broad corpus or full architectural final-state qualification.']}
    try:
        old = subprocess.check_output(['git', '-C', str(BENCH), 'show',
            'cb4378a^:overlay/cv32e40s/wrappers/cv32e40s.sv'])
        marker = b'data_rvalid_q <= data_mem_cyc && !data_mem_we && _data_mem_ack;'
        if old.count(marker) != 1 or old.count(b'.fencei_flush_ack_i  (0)') != 1:
            raise RuntimeError('historical response or fence marker changed')
        new = old.replace(marker, b'data_rvalid_q <= data_mem_cyc && _data_mem_ack;')
        actual = {'rv_bench_revision': revision(BENCH), 'core_revision': revision(CORE),
                  'config_sha256': sha(CONFIG.read_bytes()),
                  'historical_wrapper_sha256': sha(old), 'candidate_wrapper_sha256': sha(new),
                  'act_package_sha256': sha(PACKAGE.read_bytes()),
                  'smoke_memory_sha256': sha((INTERNAL / 'memory.hex').read_bytes())}
        accepted = json.loads((ROOT / 'docs/p0-cv32e40s-fence-candidate-2026-12-10.json').read_text())
        historical_report = json.loads((ROOT / 'docs/p0-cv32e40s-historical-pair-2026-12-10.json').read_text())
        for key in actual:
            source = accepted['pins'] if key == 'candidate_wrapper_sha256' else historical_report['pins']
            if source[key] != PINS[key]:
                raise RuntimeError(f'existing report pin differs: {key}')
        verilator = shutil.which('verilator')
        if not verilator:
            raise RuntimeError('Verilator executable unavailable')
        actual['verilator_version'] = subprocess.check_output([verilator, '--version'], text=True).strip()
        actual['verilator_executable_sha256'] = sha(Path(verilator).resolve().read_bytes())
        if accepted['tool']['version'] != PINS['verilator_version'] or accepted['tool']['executable_sha256'] != PINS['verilator_executable_sha256']:
            raise RuntimeError('existing report Verilator pin differs')
        sys.path.insert(0, str(TESTS / 'tools'))
        sys.path.insert(0, str(TESTS))
        from run_act4_cv32e40s_rtl import COHERENT_MEMORY, MAIN_CPP, MEMORY_BYTES
        from riscv_test_runner.core.package import initial_memory
        package = json.loads(PACKAGE.read_text())
        if (package['test_source'], package['test_id'], package['entry']) != ('ACT4', 'I-addi-00', 0):
            raise RuntimeError('ACT package metadata changed')
        memory = initial_memory(package, supported_isa={'rv32i', 'rv32im'})
        high = max(memory) + 1
        tohost = package['oracle']['address']
        if MEMORY_BYTES != 524288 or high > MEMORY_BYTES or tohost + 8 > MEMORY_BYTES:
            raise RuntimeError('coherent 512 KiB image bounds changed')
        image = ''.join(f"{int.from_bytes(bytes(memory.get(addr + i, 0) for i in range(4)), 'little'):08x}\n"
                        for addr in range(0, MEMORY_BYTES, 4)).encode()
        actual['memory_image_sha256'] = sha(image)
        report['actual_pins'] = actual
        mismatch = {key: {'expected': value, 'actual': actual[key]}
                    for key, value in PINS.items() if actual[key] != value}
        if mismatch:
            raise RuntimeError(f'pinned input mismatch: {mismatch}')
        if accepted['act_program']['memory_image_sha256'] != PINS['memory_image_sha256']:
            raise RuntimeError('existing report coherent image differs')
        report['program'] = {'memory_image_sha256': sha(image), 'bytes': MEMORY_BYTES,
                             'load_high_address': high, 'tohost_address': tohost,
                             'runtime_half_cycle_bound': 2000000}
        report['pins_verified'] = True
        top_source = (INTERNAL / 'verification_top.sv').read_text()
        if top_source.count('// Instância da primeira memória') != 1:
            raise RuntimeError('coherent memory harness marker changed')
        top = top_source.split('// Instância da primeira memória')[0] + COHERENT_MEMORY + '\nendmodule\n'
        top = once(top, 'output logic [31:0] data_in', MON_PORTS)
        top = once(top, 'endmodule', MON_ASSIGN)
        cpp = MAIN_CPP.replace('TARGET_ADDR', str(tohost))
        cpp = once(cpp, '  for (int cycle = 0;', MON_CPP + '  for (int cycle = 0;')
        cpp = once(cpp, '    top.eval();', '    sample(cycle, "PRE");\n    top.eval();\n    sample(cycle, "POST");')
        report['private_monitor'] = {'top_sha256': sha(top.encode()), 'cpp_sha256': sha(cpp.encode()),
            'signals': ['ex_wb_pipe.pc', 'ex_wb_pipe.instr.bus_resp.rdata', 'ex_wb_pipe.instr_valid',
                        'ex_wb_pipe.lsu_en', 'wb_valid', 'data_stall_wb',
                        'data request', 'data ACK', 'data response valid'],
            'sampling': 'PRE and POST top.eval per half-cycle, last 16 samples through first rising-edge store and next 24 half-cycles'}
        config = json.loads(CONFIG.read_text())
        files = [str(CORE / name) for name in (config.get('sim_files') or config['files'])]
        includes = [f'-I{CORE}'] + [f'-I{CORE / name}' for name in config['include_dirs']]
        with tempfile.TemporaryDirectory(prefix='p0-cv32e40s-wb-') as temp:
            module = types.ModuleType('core')
            module.__path__ = [str(BENCH / 'tools/wrappers/core')]
            module.BUILD_DIR = str(Path(temp) / 'build')
            module.INTERNAL_DIR = str(Path(temp) / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(BENCH / 'tools/wrappers'))
            from core import hdl_process
            base_capture = hdl_process._run_capture
            for label, wrapper_bytes in [('historical', old), ('store_response_only', new)]:
                work = Path(temp) / label
                shutil.copytree(INTERNAL, work / 'internal')
                (work / 'internal/memory.hex').write_bytes(image)
                (work / 'internal/verification_top.sv').write_text(top)
                (work / 'internal/soc_main.cpp').write_text(cpp)
                wrapper = work / 'cv32e40s.sv'
                wrapper.write_bytes(wrapper_bytes)
                module.BUILD_DIR = str(work / 'build')
                module.INTERNAL_DIR = str(work / 'internal')
                hdl_process.BUILD_DIR = module.BUILD_DIR
                hdl_process.INTERNAL_DIR = module.INTERNAL_DIR
                variant = {'wrapper_sha256': sha(wrapper_bytes), 'status': 'not_run', 'commands': [],
                           'first_store_half_cycle': None, 'samples': []}
                report['variants'][label] = variant

                def recorded(cmd, cwd, env=None, timeout=None):
                    if timeout != 300:
                        raise RuntimeError(f'command timeout differs from 300 seconds: {timeout}')
                    entry = {'argv': [str(part) for part in cmd], 'timeout_seconds': timeout}
                    variant['commands'].append(entry)
                    proc = base_capture(cmd, cwd, env=env, timeout=timeout)
                    entry['returncode'] = proc.returncode
                    if len(variant['commands']) == 2:
                        variant['first_store_half_cycle'] = next(
                            (int(line.split(':')[1]) for line in proc.stdout.splitlines()
                             if line.startswith('FIRST_STORE:')), None)
                        variant['samples'] = [parse_sample(line) for line in proc.stdout.splitlines()
                                              if line.startswith('WB:')]
                        variant['result_lines'] = [line for line in proc.stdout.splitlines()
                                                   if line.startswith(('RESULT:', '0x', 'DATA:'))][:20]
                    return proc

                hdl_process._run_capture = recorded
                hdl_process.EXPECTED_SIGNATURE = (tohost, 1)
                result = hdl_process.validate_wrapper_simulation(
                    'cv32e40s', files, includes, wrapper_path=wrapper, config_path=CONFIG,
                    second_memory=True, build_dir=work / 'build', simulation_cycles=2000000,
                    trace_all_transactions=True, timeout=300,
                    memory_file=work / 'internal/memory.hex')
                variant.update(status=result['status'], stage=result['stage'], reason=result['reason'])
                if len(variant['commands']) != 2 or any(c['returncode'] != 0 for c in variant['commands']):
                    raise RuntimeError(f'{label} compile or runtime failed: {result["status"]}: {result["reason"][:500]}')
                if variant['first_store_half_cycle'] is None or not variant['samples']:
                    raise RuntimeError(f'{label} first-store WB monitor unavailable')
        left, right = (report['variants'][key] for key in ('historical', 'store_response_only'))
        a = {(s['half_cycle'], s['phase']): s for s in left['samples']}
        b = {(s['half_cycle'], s['phase']): s for s in right['samples']}
        common = sorted(set(a) & set(b), key=lambda x: (x[0], x[1] != 'PRE'))
        fields = ('req', 'ack', 'rvalid', 'we', 'addr', 'iv', 'wv', 'stall', 'lsu', 'pc', 'instr')
        for key in common:
            diffs = {field: {'historical': a[key][field], 'store_response_only': b[key][field]}
                     for field in fields if a[key][field] != b[key][field]}
            if diffs:
                report['first_difference'] = {'half_cycle': key[0], 'phase': key[1], 'signals': diffs}
                break
        report['comparison_window_complete'] = (left['first_store_half_cycle'] == right['first_store_half_cycle']
            and len(left['samples']) == len(right['samples']) and
            {(s['half_cycle'], s['phase']) for s in left['samples']} ==
            {(s['half_cycle'], s['phase']) for s in right['samples']})
        difference = report['first_difference']
        if difference and report['comparison_window_complete']:
            key = (difference['half_cycle'], difference['phase'])
            old_sample, new_sample = a[key], b[key]
            if (old_sample['iv'] == new_sample['iv'] == 1 and old_sample['lsu'] == new_sample['lsu'] == 1
                    and old_sample['pc'] == new_sample['pc'] and old_sample['instr'] == new_sample['instr']
                    and any(field in difference['signals'] for field in ('wv', 'stall'))):
                report['first_affected_operation'] = {
                    'kind': 'WB LSU operation in bounded first-store window',
                    'pc': old_sample['pc'], 'raw_instruction': old_sample['instr'],
                    'half_cycle': key[0], 'phase': key[1],
                    'claim_limit': 'First observed WB effect in this window; architectural retirement or final-state divergence is not proven.'}
        if report['first_affected_operation'] == 'unavailable':
            report['limits'].append('The bounded monitor did not prove the first affected WB operation; first architectural divergence remains unavailable.')
        report['limits'].append('Fetch pc_if is not a store PC. Raw WB instruction is reported without decoding; no architectural retirement signal was captured.')
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
        report['limits'].append('Differential capture unavailable at the reported error; no architectural first-divergence claim.')
    finally:
        REPORT.write_text(json.dumps(report, indent=2) + '\n')
    return 0 if 'error' not in report else 1


if __name__ == '__main__':
    raise SystemExit(main())
