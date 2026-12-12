"""Bounded, passive RVFI comparison of the pinned CV32E40S A/B/C wrappers."""
from __future__ import annotations

import hashlib
import gzip
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

sys.dont_write_bytecode = True
import p0_cv32e40s_arch_differential as prior

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/p0a-cv32e40s-passive-rvfi-checkpoint.json.gz'
POST_WRITE_REPORT = ROOT / 'docs/p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz'
BASELINE = prior.CORRECTED_REPORT
RVFI_FILES = (
    'bhv/include/cv32e40s_rvfi_pkg.sv',
    'bhv/cv32e40s_rvfi_instr_obi.sv',
    'bhv/cv32e40s_rvfi_data_obi.sv',
    'bhv/cv32e40s_rvfi.sv',
    'bhv/cv32e40s_wrapper.sv',
)
SOURCE_SHA256 = {
    'bhv/include/cv32e40s_rvfi_pkg.sv': 'a923e7e5b80e0fa3be8a3be3d81541b57a974ee26ff9a84691436433bc9795e1',
    'bhv/cv32e40s_rvfi_instr_obi.sv': 'b090d85caafdc8e212d47aa5bc9d2af1b006cdfc79da3a2d72d6a6f404348a53',
    'bhv/cv32e40s_rvfi_data_obi.sv': 'a7658a2dfef1030f857f27ff8ca64670b5f5322e744120ecd442d210706742a7',
    'bhv/cv32e40s_rvfi.sv': 'c5380691ee2581678afcd471af287766885e1a14ee07d230ad8cdf1752f08fa3',
    'bhv/cv32e40s_wrapper.sv': '6d3abb6a57debdd56286f37b25a7e4d0592bc239a4d83f48e327b33426ab4eae',
}
BASELINE_SHA256 = '4cc0482e5dc1843fbca1c10cbd414aba39cf71f528a8318c704cd3f8c1ff6e19'
PRIOR_SCRIPT_SHA256 = 'fe763d7c7a714340b543adb02d6be1a3e9055b6997f9c2f2ce41eb8b00b392b6'
MIN_MEM_KIB = 12 * 1024 * 1024
MIN_TMP_BYTES = 4 * 1024 * 1024 * 1024
TIMEOUT_SECONDS = 120


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def gate_resources() -> dict:
    fields = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines() if ':' in line)
    available = int(fields['MemAvailable'].strip().split()[0])
    free = shutil.disk_usage('/tmp').free
    if available < MIN_MEM_KIB or free < MIN_TMP_BYTES:
        raise RuntimeError(f'resource gate: MemAvailable={available} KiB, /tmp free={free} bytes')
    return {'mem_available_kib': available, 'tmp_free_bytes': free}


def rvfi_wiring() -> str:
    source = (prior.CORE / RVFI_FILES[-1]).read_text()
    start = source.index('    cv32e40s_rvfi\n')
    stop = source.index('`ifdef RISCV_FORMAL\n         ,`RVFI_CONN', start)
    wiring = source[start:stop]
    if wiring.count('      rvfi_i') != 1 or wiring.count('core_i.') < 100:
        raise RuntimeError('upstream RVFI wiring shape changed')
    wiring = wiring.replace('#(.CLIC  (CLIC  ),\n        .DEBUG (DEBUG))',
                            '#(.CLIC  (0),\n        .DEBUG (1))')
    if 'CLIC  (CLIC' in wiring or '.DEBUG (DEBUG)' in wiring:
        raise RuntimeError('RVFI parameters not fixed')
    wiring = wiring.replace('core_i.', 'ptop.Processor.')
    wiring = wiring.replace('.clk_i                    ( clk_i', '.clk_i                    ( clk')
    wiring = wiring.replace('.rst_ni                   ( rst_ni', '.rst_ni                   ( rst_n')
    if wiring.count('ptop.Processor.') < 100 or 'core_i.' in wiring:
        raise RuntimeError('RVFI hierarchy rewrite incomplete')
    wiring = wiring.rstrip()
    if not wiring.endswith(')'):
        raise RuntimeError('RVFI terminal port shape changed')
    return wiring + ''',
         .rvfi_valid              ( rvfi_valid_mon ),
         .rvfi_order              ( rvfi_order_mon ),
         .rvfi_pc_rdata           ( rvfi_pc_mon ),
         .rvfi_insn               ( rvfi_insn_mon ),
         .rvfi_trap               ( rvfi_trap_local ),
         .rvfi_rd_addr            ( rvfi_rd_addr_mon ),
         .rvfi_rd_wdata           ( rvfi_rd_wdata_mon ),
         .rvfi_mem_wmask          ( rvfi_mem_wmask_local ),
         .rvfi_mem_addr           ( rvfi_mem_addr_local ),
         .rvfi_mem_wdata          ( rvfi_mem_wdata_local )
         );'''


def monitor_top(top: str, tohost: int) -> str:
    if top.count('output logic [31:0] data_in,') != 1 or top.count('endmodule') != 1:
        raise RuntimeError('private top shape changed')
    top = top.replace('output logic [31:0] data_in,',
                      'input logic final_dump, output logic [31:0] data_in,', 1)
    top = top.replace('output logic [31:0] wb_instr_mon',
                      'output logic [31:0] wb_instr_mon, output logic [31:0] tohost_word_mon', 1)
    observer = f'''
  cv32e40s_rvfi_pkg::rvfi_trap_t rvfi_trap_local;
  logic [0:0] rvfi_valid_mon;
  logic [63:0] rvfi_order_mon;
  logic [31:0] rvfi_pc_mon, rvfi_insn_mon, rvfi_rd_wdata_mon;
  logic [4:0] rvfi_rd_addr_mon;
  logic [4*cv32e40s_rvfi_pkg::NMEM-1:0] rvfi_mem_wmask_local;
  logic [32*cv32e40s_rvfi_pkg::NMEM-1:0] rvfi_mem_addr_local, rvfi_mem_wdata_local;
  assign tohost_word_mon = shared_words[{tohost // 4}];
{rvfi_wiring()}
  // Observe flopped RVFI outputs once, after the preceding rising edge.
  always @(negedge clk) if (rst_n && rvfi_valid_mon) begin
    $display("RETIRE:%0d,%08x,%08x,%0d,%0d,%08x,%0d", rvfi_order_mon,
      rvfi_pc_mon, rvfi_insn_mon, rvfi_trap_local.trap,
      rvfi_rd_addr_mon, rvfi_rd_wdata_mon, |rvfi_mem_wmask_local);
    for (int i = 0; i < cv32e40s_rvfi_pkg::NMEM; i++)
      if (rvfi_mem_wmask_local[i*4 +: 4] != 0)
        $display("RETMEM:%0d,%0d,%08x,%01x,%08x", rvfi_order_mon, i,
          rvfi_mem_addr_local[i*32 +: 32], rvfi_mem_wmask_local[i*4 +: 4],
          rvfi_mem_wdata_local[i*32 +: 32]);
  end
  always @(posedge final_dump) begin
    $display("BOUND_FINAL:%08x", shared_words[{tohost // 4}]);
    for (int i = 0; i < 32; i++)
      $display("BOUND_GPR:%0d,%08x", i,
        ptop.Processor.register_file_wrapper_i.register_file_i.mem[i]);
  end
'''
    return top.replace('endmodule', observer + '\nendmodule', 1)


def monitor_cpp(cpp: str) -> str:
    if cpp.count('  top.rst_n = 0;') != 1 or cpp.count('return 0;') != 2:
        raise RuntimeError('private C++ harness shape changed')
    cpp = cpp.replace('  top.rst_n = 0;', '  top.rst_n = 0;\n  top.final_dump = 0;', 1)
    return cpp.replace('return 0;', 'top.final_dump = 1; top.eval();\n      return 0;')


def monitor_cpp_after_tohost(cpp: str, tohost: int) -> str:
    """Observe C for eight more half-cycles without changing its tohost event."""
    marker = '''    if (top.clk && top.rst_n && top.cyc && top.stb && top.we && top.addr == TARGET_ADDR) {
      std::printf("0x%08X,0x%08X,%d\\n", top.addr, top.data_out, cycle);
      return 0;
    }'''
    replacement = '''    if (top.clk && top.rst_n && top.cyc && top.stb && top.we && top.addr == TARGET_ADDR && tohost_cycle < 0) {
      std::printf("0x%08X,0x%08X,%d\\n", top.addr, top.data_out, cycle);
      tohost_cycle = cycle;
    }
    if (tohost_cycle >= 0 && cycle >= tohost_cycle + 8) {
      return 0;
    }'''
    marker = marker.replace('TARGET_ADDR', str(tohost))
    replacement = replacement.replace('TARGET_ADDR', str(tohost))
    if cpp.count(marker) != 1:
        raise RuntimeError('tohost termination marker changed')
    cpp = cpp.replace('  for (int cycle = 0;', '  int tohost_cycle = -1;\n  for (int cycle = 0;', 1)
    return monitor_cpp(cpp.replace(marker, replacement, 1))


def preflight() -> tuple[dict, dict[str, bytes], bytes, str, str, int, list[str], list[str]]:
    if sha(BASELINE.read_bytes()) != BASELINE_SHA256 or sha(Path(prior.__file__).read_bytes()) != PRIOR_SCRIPT_SHA256:
        raise RuntimeError('accepted report or source script drifted')
    for name, digest in SOURCE_SHA256.items():
        if sha((prior.CORE / name).read_bytes()) != digest:
            raise RuntimeError(f'RVFI source drift: {name}')
    actual, wrappers, image, top, cpp, tohost, _ = prior.preflight()
    saved = json.loads(BASELINE.read_text())
    if saved['status'] != 'captured' or saved['variants']['C']['final_state']['cycle'] != 8512:
        raise RuntimeError('reference report shape changed')
    if (sha(top.encode()) != saved['monitor']['top_sha256'] or
            sha(cpp.encode()) != saved['monitor']['cpp_sha256']):
        raise RuntimeError('accepted private top or CPP bytes drifted')
    config = json.loads(prior.CONFIG.read_text())
    files = [str(prior.CORE / name) for name in (config.get('sim_files') or config['files'])]
    files[1:1] = [str(prior.CORE / RVFI_FILES[0])]
    files += [str(prior.CORE / name) for name in RVFI_FILES[1:-1]]
    includes = [f'-I{prior.CORE}'] + [f'-I{prior.CORE / name}' for name in config['include_dirs']]
    return actual, wrappers, image, monitor_top(top, tohost), monitor_cpp(cpp), tohost, files, includes


def parse_retire(stdout: str) -> dict:
    retired, writes, final = [], [], None
    for line in stdout.splitlines():
        if line.startswith('RETIRE:'):
            order, pc, insn, trap, rd, value, mem_write = line[7:].split(',')
            retired.append({'order': int(order), 'pc': pc, 'insn': insn, 'trap': int(trap),
                            'rd': int(rd), 'value': value, 'mem_write': int(mem_write)})
        elif line.startswith('RETMEM:'):
            order, slot, addr, mask, value = line[7:].split(',')
            writes.append({'order': int(order), 'slot': int(slot), 'address': addr,
                           'mask': mask, 'value': value})
        elif line.startswith('BOUND_FINAL:'):
            final = {'tohost_word': line.split(':', 1)[1], 'gpr': {}}
        elif line.startswith('BOUND_GPR:') and final is not None:
            index, value = line[10:].split(',')
            final['gpr'][int(index)] = value
    for ordinal, entry in enumerate(retired, 1):
        if entry['order'] != ordinal:
            raise RuntimeError(f'nonmonotonic RVFI order at {ordinal}: {entry["order"]}')
    if final is None or len(final['gpr']) != 32:
        raise RuntimeError('missing bounded final-state snapshot')
    return {'retired': retired, 'retired_mem_writes': writes, 'terminal_bound_snapshot': final}


def compare_prefix(subject: list[dict], reference: list[dict]) -> dict:
    for index in range(min(len(subject), len(reference))):
        if subject[index] != reference[index]:
            return {'ordinal': index + 1, 'kind': 'different_retirement',
                    'subject': subject[index], 'reference': reference[index]}
    if len(subject) < len(reference):
        return {'ordinal': len(subject) + 1, 'kind': 'missing_reference_retirement_within_bound',
                'subject': None, 'reference': reference[len(subject)]}
    return {'kind': 'no_mismatch_in_captured_reference_prefix', 'subject_count': len(subject),
            'reference_count': len(reference)}


def run(*, reference_post_write: bool = False) -> int:
    actual, wrappers, image, top, cpp, tohost, files, includes = preflight()
    if reference_post_write:
        _, _, _, _, plain_cpp, _, _ = prior.preflight()
        cpp = monitor_cpp_after_tohost(plain_cpp, tohost)
    report = {'schema': 'p0a-cv32e40s-passive-rvfi/v1', 'status': 'unavailable',
              'pins': actual, 'prior_report_sha256': BASELINE_SHA256,
              'private_top_sha256': sha(top.encode()), 'private_cpp_sha256': sha(cpp.encode()),
              'image_sha256': sha(image), 'selected_files': files, 'includes': includes,
              'variants': {}, 'p0_a': 'open', 'p1_c': 'open'}
    try:
        sys.path.insert(0, str(prior.TESTS / 'tools'))
        sys.path.insert(0, str(prior.TESTS))
        with tempfile.TemporaryDirectory(prefix='p0-cv32e40s-rvfi-') as temp:
            module = types.ModuleType('core')
            module.__path__ = [str(prior.BENCH / 'tools/wrappers/core')]
            module.BUILD_DIR = str(Path(temp) / 'build')
            module.INTERNAL_DIR = str(Path(temp) / 'internal')
            sys.modules['core'] = module
            sys.path.insert(0, str(prior.BENCH / 'tools/wrappers'))
            from core import hdl_process
            base_capture = hdl_process._run_capture
            for label in (('C',) if reference_post_write else ('C', 'A', 'B')):
                resource_gate = gate_resources()
                work = Path(temp) / label
                shutil.copytree(prior.INTERNAL, work / 'internal')
                (work / 'internal/memory.hex').write_bytes(image)
                (work / 'internal/verification_top.sv').write_text(top)
                (work / 'internal/soc_main.cpp').write_text(cpp)
                wrapper = work / 'cv32e40s.sv'
                wrapper.write_bytes(wrappers[label])
                module.BUILD_DIR = hdl_process.BUILD_DIR = str(work / 'build')
                module.INTERNAL_DIR = hdl_process.INTERNAL_DIR = str(work / 'internal')
                variant = {'wrapper_sha256': sha(wrappers[label]), 'resource_gate': resource_gate,
                           'commands': []}
                report['variants'][label] = variant

                def recorded(cmd, cwd, env=None, timeout=None):
                    if timeout != TIMEOUT_SECONDS:
                        raise RuntimeError('command timeout drifted')
                    gate_resources()
                    entry = {'argv': [str(part) for part in cmd], 'cwd': str(cwd), 'timeout_seconds': timeout}
                    variant['commands'].append(entry)
                    started = time.monotonic()
                    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
                    proc = base_capture(cmd, cwd, env=env, timeout=timeout)
                    entry.update(returncode=proc.returncode, elapsed_seconds=round(time.monotonic() - started, 3),
                                 child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                                 previous_peak_rss_kib=before,
                                 stdout_sha256=sha(proc.stdout.encode()), stderr_sha256=sha(proc.stderr.encode()))
                    if len(variant['commands']) == 2:
                        variant.update(parse_retire(proc.stdout))
                        variant['prior_parser'] = prior.parse_run(proc.stdout)
                    return proc

                hdl_process._run_capture = recorded
                hdl_process.EXPECTED_SIGNATURE = (tohost, 1)
                outcome = hdl_process.validate_wrapper_simulation(
                    'cv32e40s', files, includes, wrapper_path=wrapper, config_path=prior.CONFIG,
                    second_memory=True, build_dir=work / 'build', simulation_cycles=2000000,
                    trace_all_transactions=True, timeout=TIMEOUT_SECONDS,
                    memory_file=work / 'internal/memory.hex')
                variant.update(status=outcome['status'], stage=outcome['stage'], reason=outcome['reason'][:1000],
                               scratch_bytes=sum(p.stat().st_size for p in work.rglob('*') if p.is_file()))
                if len(variant['commands']) != 2 or any(c['returncode'] != 0 for c in variant['commands']):
                    report['reason'] = f'{label} compile/runtime failed; remaining variants not run'
                    break
                if label == 'C':
                    old = json.loads(BASELINE.read_text())['variants']['C']
                    current = variant['prior_parser']
                    if (outcome['status'] != 'pass' or current['final_state'] != old['final_state'] or
                            current['accepted_bus_events'][:8] != old['accepted_bus_events'][:8]):
                        report['reason'] = 'passive C reference changed tohost or early bus behavior; A/B not run'
                        break
                    report['reference_unchanged'] = True
            else:
                reference = report['variants']['C']
                if reference_post_write:
                    tohost_writes = [write for write in reference['retired_mem_writes']
                                     if write['address'].lower() == f'{tohost:08x}']
                    report['reference_post_write'] = {
                        'tohost_retired_writes': tohost_writes,
                        'tohost_memory_word': reference['terminal_bound_snapshot']['tohost_word'],
                    }
                    if (reference['terminal_bound_snapshot']['tohost_word'] == '00000001'
                            and tohost_writes):
                        report['status'] = 'captured'
                    else:
                        report['reason'] = 'reference tohost bus event did not become a retired write and stored value'
                else:
                    report['first_retirement_differences'] = {
                        label: compare_prefix(report['variants'][label]['retired'], reference['retired'])
                        for label in ('A', 'B')}
                    report['status'] = 'captured'
    except Exception as error:
        report['reason'] = f'{type(error).__name__}: {error}'
    encoded = (json.dumps(report, indent=2) + '\n').encode()
    (POST_WRITE_REPORT if reference_post_write else REPORT).write_bytes(
        gzip.compress(encoded, compresslevel=9, mtime=0))
    return 0 if report['status'] == 'captured' else 1


if __name__ == '__main__':
    if sys.argv[1:] == ['--preflight']:
        _, _, image, top, cpp, _, files, _ = preflight()
        print(json.dumps({'image_sha256': sha(image), 'top_sha256': sha(top.encode()),
                          'cpp_sha256': sha(cpp.encode()), 'selected_files': files}, indent=2))
    elif sys.argv[1:] == ['--reference-post-write']:
        raise SystemExit(run(reference_post_write=True))
    elif not sys.argv[1:]:
        raise SystemExit(run())
    else:
        raise SystemExit('usage: p0_cv32e40s_passive_rvfi.py [--preflight|--reference-post-write]')
