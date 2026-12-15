"""One bounded HDL run of the pinned VexRiscv Dual simulation candidate."""

import ast
import hashlib
from pathlib import Path
import re
import shutil
import subprocess

from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan
from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual
from core.vexriscv_dual_selected_renderer import (
    render_selected_vexriscv_dual_simulation,
    verify_selected_vexriscv_dual_text,
)


ROOT = Path(__file__).resolve().parents[1]
VEX = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv/VexRiscv.v')
ENDPOINT = ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'
SAVED = ROOT / 'core/data/p2a-vex-top-observation-2026-12-14.json'
PRIOR = ROOT / 'tests/test_p2a_vexriscv_real_first_fetch.py'
RENDERER = ROOT / 'core/vexriscv_dual_selected_renderer.py'
PINS = {
    pin._CONFIG: '0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6',
    VEX: '465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f',
    ENDPOINT: '345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5',
    SAVED: '7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884',
    PRIOR: '60e04aaee441640a7ea3a98053b8bbb23582c16fee6a1ee219e29a5b9a4d9112',
    RENDERER: 'eb0693f2ef32a63efd0fe8fd705d5e87fa31370b1d53971a76af5b924f30cb30',
    Path('/usr/bin/verilator'): 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}


def _bench() -> str:
    """Retain the independently delayed sinks from the source-pinned direct run."""
    node = next(row.value for row in ast.parse(PRIOR.read_text()).body
                if isinstance(row, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == 'BENCH'
                    for target in row.targets))
    original = ast.literal_eval(node)
    begin = original.index('  VexRiscv cpu (')
    end = original.index('  // Two independent sinks.', begin)
    wrapper = """  processorci_top dut (
    .clk_core(clk), .rst_n(~reset),
    .core_sink_quiesced_i(1'b1), .data_mem_sink_quiesced_i(1'b1),
    .core_cyc(core_cyc), .core_stb(core_stb), .core_we(core_we),
    .core_sel(core_sel), .core_addr(core_addr),
    .core_data_out(core_wdata), .core_data_in(core_rdata), .core_ack(core_ack),
    .data_mem_cyc(data_mem_cyc), .data_mem_stb(data_mem_stb),
    .data_mem_we(data_mem_we), .data_mem_sel(data_mem_sel),
    .data_mem_addr(data_mem_addr), .data_mem_data_out(data_mem_wdata),
    .data_mem_data_in(data_mem_rdata), .data_mem_ack(data_mem_ack)
  );
"""
    for prefix, bus in (('iBusWishbone', 'i'), ('dBusWishbone', 'd')):
        for suffix, signal in (
                ('CYC', 'cyc'), ('STB', 'stb'), ('WE', 'we'), ('ADR', 'adr'),
                ('DAT_MISO', 'rdata'), ('DAT_MOSI', 'wdata'),
                ('SEL', 'sel'), ('ACK', 'ack'), ('ERR', 'err'),
                ('CTI', 'cti'), ('BTE', 'bte')):
            wrapper += f'  assign {prefix}_{suffix} = dut.{bus}_cpu_{signal};\n'
    text = original[:begin] + wrapper + '\n' + original[end:]
    assert text.count('processorci_top dut (') == 1
    assert 'VexRiscv cpu (' not in text
    assert 'vexriscv_wb_word30_endpoint #(' not in text
    assert text.count('  initial begin\n') == 1
    assert text.count('        $finish;\n') == 1
    text = text.split('  initial begin\n', 1)[0] + """  initial begin
    bit completed = 0;
    repeat (8) tick();
    reset = 0;
    repeat (500) begin
      tick();
      if (execution_markers >= 1 && cpu_i_responses >= 8) begin
        completed = 1;
        break;
      end
    end
    if (!completed || i_sink_requests < 8 || i_sink_responses < 8 ||
        cpu_i_responses < 8 || core_err || data_mem_err)
      $fatal(1, "cache-line/execute incomplete within 500 cycles; i_req=%0d i_ack=%0d cpu_ack=%0d execute=%0d d_req=%0d",
             i_sink_requests, i_sink_responses, cpu_i_responses,
             execution_markers, d_sink_requests);
    $display("VEX_CACHE_LINE_PASS i_req=%0d i_sink_ack=%0d cpu_ack=%0d execute=%0d d_req=%0d d_ack=%0d",
             i_sink_requests, i_sink_responses, cpu_i_responses,
             execution_markers, d_sink_requests, d_sink_responses);
    $finish;
  end
endmodule
"""
    assert text.count('if (!completed ||') == 1
    assert text.count('$fatal(1, "cache-line/execute incomplete') == 1
    assert text.index('if (!completed ||') < text.index('VEX_CACHE_LINE_PASS')
    return text.replace('cpu.lastStage', 'dut.Processor.lastStage')


def test_pinned_generated_vexriscv_instruction_burst(tmp_path):
    for path, expected in PINS.items():
        assert path.is_file() and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    head = subprocess.check_output(['git', '-C', str(VEX.parent), 'rev-parse', 'HEAD'],
                                   text=True).strip()
    assert head == '2130484fe93c04edc0f17a4991108fdef9db89b3'
    admission = pin.admit_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT, SAVED, pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(pin._CONFIG, pin._CHECKOUT, SAVED)
    plan = build_pinned_vexriscv_dual_direct_plan(
        admission, protocol, interrupt_policy='interrupts-low-v1',
        error_policy='error-free-sink-v1',
        burst_policy='linear-cti-bte-per-beat-v1')
    generated = render_selected_vexriscv_dual_simulation(
        plan, sink_policy='error-free-sink-v1')
    verify_selected_vexriscv_dual_text(generated, plan,
                                       sink_policy='error-free-sink-v1')
    mem = next(int(line.split()[1]) * 1024 for line in
               Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    assert mem >= 12 * 1024**3 and shutil.disk_usage(tmp_path).free >= 4 * 1024**3

    wrapper = tmp_path / 'processorci_top.sv'
    bench = tmp_path / 'tb.sv'
    wrapper.write_text(generated)
    bench.write_text(_bench())
    obj = tmp_path / 'obj'
    argv = ['/usr/bin/verilator', '--binary', '--timing', '-j', '1',
            '-Wno-fatal', '--top-module', 'tb', '--Mdir', str(obj),
            str(bench), str(wrapper), str(VEX), str(ENDPOINT)]
    (tmp_path / 'compile.argv').write_text('\n'.join(argv) + '\n')
    compile_result = subprocess.run(argv, capture_output=True, text=True,
                                    timeout=180, check=False)
    (tmp_path / 'compile.stdout').write_text(compile_result.stdout)
    (tmp_path / 'compile.stderr').write_text(compile_result.stderr)
    assert compile_result.returncode == 0, compile_result.stderr
    run_argv = [str(obj / 'Vtb')]
    (tmp_path / 'run.argv').write_text('\n'.join(run_argv) + '\n')
    run = subprocess.run(run_argv, capture_output=True, text=True,
                         timeout=15, check=False)
    (tmp_path / 'run.stdout').write_text(run.stdout)
    (tmp_path / 'run.stderr').write_text(run.stderr)
    assert run.returncode == 0, run.stdout + run.stderr
    assert '%Fatal' not in run.stdout + run.stderr, run.stdout + run.stderr
    match = re.search(r'VEX_CACHE_LINE_PASS i_req=(\d+) i_sink_ack=(\d+) '
                      r'cpu_ack=(\d+) execute=(\d+) d_req=(\d+) d_ack=(\d+)',
                      run.stdout)
    assert match is not None, run.stdout
    i_requests, sink_acks, cpu_acks, executions, _, _ = map(int, match.groups())
    assert i_requests >= 8 and sink_acks >= 8 and cpu_acks >= 8
    assert executions >= 1
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
