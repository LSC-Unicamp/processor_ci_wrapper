"""One pinned public Vex Dual store/load through independent delayed sinks."""

import hashlib
import importlib.util
from pathlib import Path
import re
import shutil
import subprocess

import main
from core import vexriscv_dual_admission as pin
from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan
from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual
from core.vexriscv_dual_selected_renderer import render_selected_vexriscv_dual_simulation


ROOT = Path(__file__).resolve().parents[1]
VEX = pin._CHECKOUT / 'VexRiscv.v'
ENDPOINT = ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'
SAVED = ROOT / 'core/data/p2a-vex-top-observation-2026-12-14.json'
RENDERER = ROOT / 'core/vexriscv_dual_selected_renderer.py'
PRIOR = ROOT / 'tests/test_p2a_vexriscv_generated_dual_hdl.py'
FIXED_SHA = 'af1499bc47f9de177a48ba4a9c47745db7d82923ae5cee4152602a5838547a22'
PINS = {
    ROOT / 'main.py': '479e0ad6fa14eaa15767d5acb072e14e5c7e20509ac6a3db2b6fbae71f33625f',
    pin._CONFIG: '0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6',
    VEX: '465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f',
    ENDPOINT: '345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5',
    SAVED: '7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884',
    RENDERER: 'eb0693f2ef32a63efd0fe8fd705d5e87fa31370b1d53971a76af5b924f30cb30',
    PRIOR: 'b3b7c07ac1b0a75dfe5e6b1e54da432d5694381fdfe03a5ac42ecfd3da5280c6',
    Path('/usr/bin/verilator'): 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}


def _replace_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new, 1)


def _bench() -> str:
    spec = importlib.util.spec_from_file_location('accepted_vex_bench', PRIOR)
    assert spec is not None and spec.loader is not None
    accepted = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(accepted)
    text = accepted._bench()
    text = _replace_once(text,
        ".core_sink_quiesced_i(1'b1), .data_mem_sink_quiesced_i(1'b1)",
        '.core_sink_quiesced_i(i_sink_quiesced), '
        '.data_mem_sink_quiesced_i(d_sink_quiesced)')
    text = _replace_once(text, '  processorci_top dut (', """  logic i_sink_quiesced, d_sink_quiesced;
  assign i_sink_quiesced = !core_cyc && i_wait == 0 && !core_ack;
  assign d_sink_quiesced = !data_mem_cyc && d_wait == 0 && !data_mem_ack;

  processorci_top dut (""")
    text = _replace_once(text, '  logic [31:0] data_mem_rdata = 0;',
                         '  logic [31:0] data_mem_rdata = 0;\n'
                         '  logic [31:0] stored_word = 0;')
    text = _replace_once(text, '  int cpu_i_responses = 0;',
                         '  int cpu_i_responses = 0, cpu_d_responses = 0;\n'
                         '  int load_writebacks = 0, reset_edges = 0;')
    text = _replace_once(text, '  // Two independent sinks.', """  // RV32I: lui x1,0xf0001; addi x2,x0,42; sw x2,0(x1);
  // lw x3,0(x1); then NOP. Vex source treats top nibble F as uncached IO.
  function automatic logic [31:0] program_word(input logic [29:0] word_addr);
    case (word_addr)
      30'h2000_0000: program_word = 32'hf000_10b7;
      30'h2000_0001: program_word = 32'h02a0_0113;
      30'h2000_0002: program_word = 32'h0020_a023;
      30'h2000_0003: program_word = 32'h0000_a183;
      default:       program_word = 32'h0000_0013;
    endcase
  endfunction

  always @(posedge clk) if (reset) begin
    reset_edges++;
    if (reset_edges > 2 &&
        (core_cyc || core_stb || data_mem_cyc || data_mem_stb ||
         core_ack || data_mem_ack || !i_sink_quiesced || !d_sink_quiesced))
      $fatal(1, "reset/quiescence sink attestation failed");
  end

  // Two independent sinks.""")
    text = _replace_once(text, '          held_i_addr = core_addr;',
                         '          held_i_addr = core_addr;\n'
                         '          core_rdata = program_word(iBusWishbone_ADR);')
    text = _replace_once(text,
                         "iBusWishbone_DAT_MISO !== 32'h0000_0013 ||",
                         'iBusWishbone_DAT_MISO !== '
                         'program_word(iBusWishbone_ADR) ||')
    start = text.index('      if (data_mem_cyc && data_mem_stb) begin')
    end = text.index('    end\n  end\n\n  always @(posedge clk)', start)
    text = text[:start] + """      if (data_mem_cyc && data_mem_stb) begin
        if (d_wait == 0) begin
          d_sink_requests++;
          held_d_addr = data_mem_addr;
          held_d_wdata = data_mem_wdata;
          held_d_sel = data_mem_sel;
          held_d_we = data_mem_we;
          if (d_sink_requests > 2 || data_mem_addr != 32'hf000_1000 ||
              dBusWishbone_ADR != 30'h3c00_0400 || data_mem_sel != 4'hf ||
              dBusWishbone_CTI != 3'b000 || dBusWishbone_BTE != 2'b00 ||
              data_mem_we != (d_sink_requests == 1) ||
              (d_sink_requests == 1 && data_mem_wdata != 32'd42))
            $fatal(1, "data request %0d mismatch: addr=%h word=%h we=%b sel=%h cti=%b data=%h",
                   d_sink_requests, data_mem_addr, dBusWishbone_ADR,
                   data_mem_we, data_mem_sel, dBusWishbone_CTI, data_mem_wdata);
        end else if ({data_mem_addr, data_mem_wdata, data_mem_sel, data_mem_we} !==
                     {held_d_addr, held_d_wdata, held_d_sel, held_d_we})
          $fatal(1, "data request changed before response");
        d_wait++;
        if (d_wait == 3) begin
          if (data_mem_we) stored_word = data_mem_wdata;
          else data_mem_rdata = stored_word;
          data_mem_ack = 1;
          d_sink_responses++;
        end
        if (d_wait > 3) $fatal(1, "data request held past ACK");
      end else begin
        if (d_wait > 0 && d_wait != 3)
          $fatal(1, "data request withdrawn before delayed ACK");
        d_wait = 0;
        data_mem_ack = 0;
      end
""" + text[end:]
    text = _replace_once(text,
        "if (dut.Processor.lastStageIsFiring && dut.Processor.lastStagePc == 32'h8000_0000 &&\n"
        "        dut.Processor.lastStageInstruction == 32'h0000_0013)",
        "if (dut.Processor.lastStageIsFiring && dut.Processor.lastStagePc == 32'h8000_0010 &&\n"
        "        dut.Processor.lastStageInstruction == 32'h0000_0013)")
    text = _replace_once(text, '      execution_markers++;', """      execution_markers++;
    if (dBusWishbone_CYC && dBusWishbone_STB && dBusWishbone_ACK) begin
      if (dBusWishbone_ERR || dBusWishbone_ADR != 30'h3c00_0400 ||
          dBusWishbone_WE != (cpu_d_responses == 0) ||
          (cpu_d_responses == 1 && dBusWishbone_DAT_MISO != 32'd42))
        $fatal(1, "CPU data response %0d mismatch: adr=%h we=%b data=%h err=%b",
               cpu_d_responses + 1, dBusWishbone_ADR, dBusWishbone_WE,
               dBusWishbone_DAT_MISO, dBusWishbone_ERR);
      cpu_d_responses++;
    end
    if (dut.Processor.lastStageIsFiring &&
        dut.Processor.lastStagePc == 32'h8000_000c &&
        dut.Processor.lastStageInstruction == 32'h0000_a183) begin
      if (!dut.Processor.lastStageRegFileWrite_valid ||
          dut.Processor.lastStageRegFileWrite_payload_address != 5'd3 ||
          dut.Processor.lastStageRegFileWrite_payload_data != 32'd42)
        $fatal(1, "load writeback mismatch: rd=%0d data=%h",
               dut.Processor.lastStageRegFileWrite_payload_address,
               dut.Processor.lastStageRegFileWrite_payload_data);
      load_writebacks++;
    end""")
    initial = text.index('  initial begin\n')
    text = text[:initial] + """  initial begin
    bit completed = 0;
    repeat (8) tick();
    reset = 0;
    repeat (700) begin
      tick();
      if (execution_markers >= 1 && load_writebacks >= 1 &&
          d_sink_responses >= 2 && cpu_d_responses >= 2) begin
        completed = 1;
        break;
      end
    end
    if (!completed || i_sink_requests < 8 || i_sink_responses < 8 ||
        cpu_i_responses < 8 || d_sink_requests != 2 || d_sink_responses != 2 ||
        cpu_d_responses != 2 || stored_word != 32'd42 || core_err || data_mem_err)
      $fatal(1, "store/load incomplete: i_req=%0d i_ack=%0d d_req=%0d d_ack=%0d cpu_d=%0d wb=%0d exec=%0d stored=%h",
             i_sink_requests, i_sink_responses, d_sink_requests,
             d_sink_responses, cpu_d_responses, load_writebacks,
             execution_markers, stored_word);
    $display("VEX_PUBLIC_DATA_PASS i_req=%0d i_ack=%0d d_req=%0d d_ack=%0d cpu_d=%0d wb=%0d exec=%0d stored=%h",
             i_sink_requests, i_sink_responses, d_sink_requests,
             d_sink_responses, cpu_d_responses, load_writebacks,
             execution_markers, stored_word);
    $finish;
  end
endmodule
"""
    trace = """  // First sink ACK and twenty following pre-edge CPU/endpoint samples.
  int trace_cycle = 0;
  int first_data_ack_cycle = -1;
  always @(posedge clk) if (!reset) begin
    trace_cycle++;
    if (first_data_ack_cycle < 0 && data_mem_ack)
      first_data_ack_cycle = trace_cycle;
    if (first_data_ack_cycle >= 0 &&
        trace_cycle <= first_data_ack_cycle + 20)
      $display("DATA_TRACE cycle=%0d since_ack=%0d cpu_cyc=%b cpu_stb=%b cpu_we=%b cpu_adr=%h cpu_cti=%b io_rvalid=%b cache_valid=%b dbus_ready=%b ep_state=%0d sink_req=%0d sink_ack=%b sink_acks=%0d pc=%h retire=%b inst=%h",
               trace_cycle, trace_cycle - first_data_ack_cycle,
               dBusWishbone_CYC, dBusWishbone_STB, dBusWishbone_WE,
               dBusWishbone_ADR, dBusWishbone_CTI,
               dut.Processor.io_mem_cmd_rValid,
               dut.Processor.dataCache_1_io_mem_cmd_valid,
               dut.Processor.dBus_cmd_ready, dut.data_endpoint.state,
               d_sink_requests, data_mem_ack, d_sink_responses,
               dut.Processor.lastStagePc,
               dut.Processor.lastStageIsFiring,
               dut.Processor.lastStageInstruction);
  end

"""
    text = _replace_once(text, '  initial begin\n', trace + '  initial begin\n')
    assert text.count('DATA_TRACE cycle=') == 1
    assert text.count('if (!completed ||') == 1
    assert text.count('$finish;') == 1
    assert text.index('if (!completed ||') < text.index('VEX_PUBLIC_DATA_PASS')
    return text


def test_pinned_public_vexriscv_store_load(tmp_path):
    for path, expected in PINS.items():
        assert path.is_file() and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    head = subprocess.check_output(['git', '-C', str(VEX.parent), 'rev-parse', 'HEAD'],
                                   text=True).strip()
    assert head == '2130484fe93c04edc0f17a4991108fdef9db89b3'
    selected = main.VexRiscvDualSimulationSelection(
        'SIMULATION', 'error-free-sink-v1',
        'core_sink_quiesced_i', 'data_mem_sink_quiesced_i')
    output = tmp_path / 'public' / 'output'
    main.build_wrapper(str(pin._CONFIG.parent), 'VexRiscv', 10, 'unused',
                       str(pin._CHECKOUT), str(output), False, False,
                       vexriscv_dual_simulation=selected,
                       require_selected_p2b_binding=True)
    wrapper = output / 'VexRiscv.sv'
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == FIXED_SHA
    admission = pin.admit_pinned_vexriscv_dual(
        pin._CONFIG, pin._CHECKOUT, SAVED, pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(pin._CONFIG, pin._CHECKOUT, SAVED)
    plan = build_pinned_vexriscv_dual_direct_plan(
        admission, protocol, interrupt_policy='interrupts-low-v1',
        error_policy='error-free-sink-v1',
        burst_policy='linear-cti-bte-per-beat-v1')
    assert wrapper.read_text() == render_selected_vexriscv_dual_simulation(
        plan, sink_policy='error-free-sink-v1')
    mem = next(int(line.split()[1]) * 1024 for line in
               Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    assert mem >= 12 * 1024**3 and shutil.disk_usage(tmp_path).free >= 4 * 1024**3
    bench = tmp_path / 'tb.sv'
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
    match = re.search(r'VEX_PUBLIC_DATA_PASS i_req=(\d+) i_ack=(\d+) '
                      r'd_req=(\d+) d_ack=(\d+) cpu_d=(\d+) wb=(\d+) '
                      r'exec=(\d+) stored=([0-9a-f]+)', run.stdout)
    assert match is not None, run.stdout
    i_req, i_ack, d_req, d_ack, cpu_d, wb, execute = map(int, match.groups()[:7])
    assert i_req >= 8 and i_ack >= 8
    assert (d_req, d_ack, cpu_d, wb) == (2, 2, 2, 1)
    assert execute >= 1 and int(match.group(8), 16) == 42
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
