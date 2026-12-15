"""One pinned VexRiscv cache-line fill through independent word30 endpoints."""

import hashlib
from pathlib import Path
import re
import shutil
import subprocess

from core import vexriscv_dual_admission as top_pin
from core.vexriscv_dual_direct_plan import build_pinned_vexriscv_dual_direct_plan
from core.vexriscv_dual_protocol import classify_pinned_vexriscv_dual


ROOT = Path(__file__).resolve().parents[1]
VEX = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/VexRiscv/VexRiscv.v')
CONFIG = Path('/home/gabcro/Code/Processor_CI/RV-Bench/config/cores/VexRiscv.json')
ENDPOINT = ROOT / 'internal/vexriscv_wb_word30_endpoint.sv'
SAVED = ROOT / 'core/data/p2a-vex-top-observation-2026-12-14.json'
PLAN = ROOT / 'core/vexriscv_dual_direct_plan.py'
PINS = {
    CONFIG: '0b93b78d9e513a3dc690a4b1ab4616cf1e240725966b4d42f13a3f72b9c05ce6',
    VEX: '465818cbe2ff15dce9fc73f1508b9513eb5eefdaa8700ed75757ca7001167b8f',
    ENDPOINT: '345f98d301fe16a8d707d7fca381258060244fe7b037fc0f731da0568d11d5f5',
    SAVED: '7b4ce264ffa7273e4cf5e9b69d9499a289cdb3dc6d6eb8f09e262c7e99599884',
    PLAN: 'fe4143ff1b2808d401d301a31ea0e5966fb276602ab290352d9e2ba2c99066fa',
    Path('/usr/bin/verilator'): 'd74a5f9cbe9665135fcdcfe2415894e26951d98eb5f01621c38955e6845003d9',
}

BENCH = r"""
module tb;
  logic clk = 0, reset = 1;
  logic iBusWishbone_CYC, iBusWishbone_STB, iBusWishbone_WE;
  logic [29:0] iBusWishbone_ADR;
  logic [31:0] iBusWishbone_DAT_MISO, iBusWishbone_DAT_MOSI;
  logic [3:0] iBusWishbone_SEL;
  logic iBusWishbone_ACK, iBusWishbone_ERR;
  logic [2:0] iBusWishbone_CTI;
  logic [1:0] iBusWishbone_BTE;
  logic dBusWishbone_CYC, dBusWishbone_STB, dBusWishbone_WE;
  logic [29:0] dBusWishbone_ADR;
  logic [31:0] dBusWishbone_DAT_MISO, dBusWishbone_DAT_MOSI;
  logic [3:0] dBusWishbone_SEL;
  logic dBusWishbone_ACK, dBusWishbone_ERR;
  logic [2:0] dBusWishbone_CTI;
  logic [1:0] dBusWishbone_BTE;

  logic core_cyc, core_stb, core_we;
  logic [3:0] core_sel;
  logic [31:0] core_addr, core_wdata;
  logic [31:0] core_rdata = 32'h0000_0013;
  logic core_ack = 0, core_err = 0;
  logic data_mem_cyc, data_mem_stb, data_mem_we;
  logic [3:0] data_mem_sel;
  logic [31:0] data_mem_addr, data_mem_wdata;
  logic [31:0] data_mem_rdata = 0;
  logic data_mem_ack = 0, data_mem_err = 0;
  int i_wait = 0, d_wait = 0;
  int i_sink_requests = 0, i_sink_responses = 0;
  int d_sink_requests = 0, d_sink_responses = 0;
  int cpu_i_responses = 0;
  int execution_markers = 0;
  logic [31:0] held_i_addr, held_i_wdata, held_d_addr, held_d_wdata;
  logic [3:0] held_i_sel, held_d_sel;
  logic held_i_we, held_d_we;

  VexRiscv cpu (
    .timerInterrupt(1'b0), .externalInterrupt(1'b0),
    .softwareInterrupt(1'b0),
    .iBusWishbone_CYC(iBusWishbone_CYC),
    .iBusWishbone_STB(iBusWishbone_STB),
    .iBusWishbone_ACK(iBusWishbone_ACK),
    .iBusWishbone_WE(iBusWishbone_WE),
    .iBusWishbone_ADR(iBusWishbone_ADR),
    .iBusWishbone_DAT_MISO(iBusWishbone_DAT_MISO),
    .iBusWishbone_DAT_MOSI(iBusWishbone_DAT_MOSI),
    .iBusWishbone_SEL(iBusWishbone_SEL),
    .iBusWishbone_ERR(iBusWishbone_ERR),
    .iBusWishbone_CTI(iBusWishbone_CTI),
    .iBusWishbone_BTE(iBusWishbone_BTE),
    .dBusWishbone_CYC(dBusWishbone_CYC),
    .dBusWishbone_STB(dBusWishbone_STB),
    .dBusWishbone_ACK(dBusWishbone_ACK),
    .dBusWishbone_WE(dBusWishbone_WE),
    .dBusWishbone_ADR(dBusWishbone_ADR),
    .dBusWishbone_DAT_MISO(dBusWishbone_DAT_MISO),
    .dBusWishbone_DAT_MOSI(dBusWishbone_DAT_MOSI),
    .dBusWishbone_SEL(dBusWishbone_SEL),
    .dBusWishbone_ERR(dBusWishbone_ERR),
    .dBusWishbone_CTI(dBusWishbone_CTI),
    .dBusWishbone_BTE(dBusWishbone_BTE),
    .clk(clk), .reset(reset)
  );

  vexriscv_wb_word30_endpoint #(.READ_ONLY(1'b1)) instruction_endpoint (
    .clk(clk), .reset(reset), .sink_quiesced_i(1'b1),
    .cpu_cyc_i(iBusWishbone_CYC), .cpu_stb_i(iBusWishbone_STB),
    .cpu_we_i(iBusWishbone_WE), .cpu_sel_i(iBusWishbone_SEL),
    .cpu_adr_i(iBusWishbone_ADR), .cpu_dat_o_i(32'b0),
    .cpu_cti_i(iBusWishbone_CTI), .cpu_bte_i(iBusWishbone_BTE),
    .cpu_dat_i_o(iBusWishbone_DAT_MISO),
    .cpu_ack_o(iBusWishbone_ACK), .cpu_err_o(iBusWishbone_ERR),
    .wb_cyc_o(core_cyc), .wb_stb_o(core_stb), .wb_we_o(core_we),
    .wb_sel_o(core_sel), .wb_adr_o(core_addr), .wb_dat_o(core_wdata),
    .wb_dat_i(core_rdata), .wb_ack_i(core_ack), .wb_err_i(core_err)
  );
  vexriscv_wb_word30_endpoint #(.READ_ONLY(1'b0)) data_endpoint (
    .clk(clk), .reset(reset), .sink_quiesced_i(1'b1),
    .cpu_cyc_i(dBusWishbone_CYC), .cpu_stb_i(dBusWishbone_STB),
    .cpu_we_i(dBusWishbone_WE), .cpu_sel_i(dBusWishbone_SEL),
    .cpu_adr_i(dBusWishbone_ADR), .cpu_dat_o_i(dBusWishbone_DAT_MOSI),
    .cpu_cti_i(dBusWishbone_CTI), .cpu_bte_i(dBusWishbone_BTE),
    .cpu_dat_i_o(dBusWishbone_DAT_MISO),
    .cpu_ack_o(dBusWishbone_ACK), .cpu_err_o(dBusWishbone_ERR),
    .wb_cyc_o(data_mem_cyc), .wb_stb_o(data_mem_stb),
    .wb_we_o(data_mem_we), .wb_sel_o(data_mem_sel),
    .wb_adr_o(data_mem_addr), .wb_dat_o(data_mem_wdata),
    .wb_dat_i(data_mem_rdata), .wb_ack_i(data_mem_ack),
    .wb_err_i(data_mem_err)
  );

  // Two independent sinks. ACK follows three checked stable falling-edge
  // samples. No response is derived combinationally from a CPU request.
  always @(negedge clk) begin
    if (reset) begin
      i_wait = 0; d_wait = 0; core_ack = 0; data_mem_ack = 0;
    end else begin
      if (core_cyc && core_stb) begin
        if (i_wait == 0) begin
          i_sink_requests++;
          held_i_addr = core_addr;
          held_i_wdata = core_wdata;
          held_i_sel = core_sel;
          held_i_we = core_we;
          if (i_sink_requests <= 8 &&
              !(core_addr == (32'h8000_0000 + 4 * (i_sink_requests - 1)) &&
                iBusWishbone_ADR == (30'h2000_0000 + (i_sink_requests - 1)) &&
                !core_we && core_sel == 4'hf && core_wdata == 0 &&
                iBusWishbone_CTI == (i_sink_requests == 8 ? 3'b111 : 3'b010) &&
                iBusWishbone_BTE == 0))
            $fatal(1, "instruction beat %0d shape/word/byte/CTI mismatch: word=%h byte=%h cti=%b",
                   i_sink_requests, iBusWishbone_ADR, core_addr, iBusWishbone_CTI);
        end else if ({core_addr, core_wdata, core_sel, core_we} !==
                     {held_i_addr, held_i_wdata, held_i_sel, held_i_we})
          $fatal(1, "instruction request changed before response");
        i_wait++;
        if (i_wait == 3) begin
          core_ack = 1;
          i_sink_responses++;
        end
        if (i_wait > 3) $fatal(1, "instruction request held past ACK");
      end else begin
        if (i_wait > 0 && i_wait != 3)
          $fatal(1, "instruction request withdrawn before delayed ACK");
        i_wait = 0;
        core_ack = 0;
      end
      if (data_mem_cyc && data_mem_stb) begin
        if (d_wait == 0) begin
          d_sink_requests++;
          held_d_addr = data_mem_addr;
          held_d_wdata = data_mem_wdata;
          held_d_sel = data_mem_sel;
          held_d_we = data_mem_we;
        end else if ({data_mem_addr, data_mem_wdata, data_mem_sel, data_mem_we} !==
                     {held_d_addr, held_d_wdata, held_d_sel, held_d_we})
          $fatal(1, "data request changed before response");
        d_wait++;
        if (d_wait == 3) begin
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
    end
  end

  always @(posedge clk) if (!reset) begin
    if (iBusWishbone_CYC && iBusWishbone_STB && iBusWishbone_ACK) begin
      if (iBusWishbone_ERR || iBusWishbone_DAT_MISO !== 32'h0000_0013 ||
          (cpu_i_responses < 8 &&
           (iBusWishbone_ADR != (30'h2000_0000 + cpu_i_responses) ||
            iBusWishbone_CTI != (cpu_i_responses == 7 ? 3'b111 : 3'b010))))
        $fatal(1, "CPU instruction response %0d mismatch: word=%h cti=%b err=%b",
               cpu_i_responses + 1, iBusWishbone_ADR, iBusWishbone_CTI,
               iBusWishbone_ERR);
      cpu_i_responses++;
    end
    if (cpu.lastStageIsFiring && cpu.lastStagePc == 32'h8000_0000 &&
        cpu.lastStageInstruction == 32'h0000_0013)
      execution_markers++;
  end

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  initial begin
    repeat (8) tick();
    reset = 0;
    repeat (500) begin
      tick();
      if (execution_markers >= 1 && cpu_i_responses >= 8) begin
        if (i_sink_requests < 8 || i_sink_responses < 8 ||
            cpu_i_responses < 8 || core_err || data_mem_err)
          $fatal(1, "cache-line request/response counts mismatch");
        $display("VEX_CACHE_LINE_PASS i_req=%0d i_sink_ack=%0d cpu_ack=%0d execute=%0d d_req=%0d d_ack=%0d",
                 i_sink_requests, i_sink_responses, cpu_i_responses,
                 execution_markers, d_sink_requests, d_sink_responses);
        $finish;
      end
    end
    $fatal(1, "cache-line/execute incomplete within 500 cycles; i_req=%0d i_ack=%0d cpu_ack=%0d execute=%0d d_req=%0d",
           i_sink_requests, i_sink_responses, cpu_i_responses,
           execution_markers, d_sink_requests);
  end
endmodule
"""


def test_vexriscv_pinned_cache_line(tmp_path):
    for path, expected in PINS.items():
        assert path.is_file() and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
    head = subprocess.check_output(['git', '-C', str(VEX.parent), 'rev-parse', 'HEAD'],
                                   text=True).strip()
    assert head == '2130484fe93c04edc0f17a4991108fdef9db89b3'
    admission = top_pin.admit_pinned_vexriscv_dual(
        CONFIG, VEX.parent, SAVED, top_pin.pinned_vexriscv_roles())
    protocol = classify_pinned_vexriscv_dual(CONFIG, VEX.parent, SAVED)
    plan = build_pinned_vexriscv_dual_direct_plan(
        admission, protocol, interrupt_policy='interrupts-low-v1',
        error_policy='error-free-sink-v1',
        burst_policy='linear-cti-bte-per-beat-v1')
    assert len(plan.bindings) == 27 and plan.status == 'plan_only'
    cpu_map = BENCH.split('VexRiscv cpu (', 1)[1].split(');', 1)[0]
    connections = re.findall(r'\.(\w+)\s*\(([^()]*)\)', cpu_map)
    assert len(connections) == 27
    actual = dict(connections)
    assert set(actual) == {item.port for item in plan.bindings}
    for item in plan.bindings:
        expected = ("1'b0" if item.port.endswith('Interrupt') else
                    item.port if item.port not in ('clk', 'reset') else item.port)
        assert actual[item.port] == expected, item.port
    for instance, prefix, target in (
            ('instruction_endpoint', 'iBusWishbone', 'core'),
            ('data_endpoint', 'dBusWishbone', 'data_mem')):
        block = BENCH.split(f') {instance} (', 1)[1].split(');', 1)[0]
        rows = re.findall(r'\.(\w+)\s*\(([^()]*)\)', block)
        wired = dict(rows)
        expected = {
            'cpu_cyc_i': f'{prefix}_CYC', 'cpu_stb_i': f'{prefix}_STB',
            'cpu_we_i': f'{prefix}_WE', 'cpu_sel_i': f'{prefix}_SEL',
            'cpu_adr_i': f'{prefix}_ADR',
            'cpu_dat_o_i': ("32'b0" if target == 'core' else
                            'dBusWishbone_DAT_MOSI'),
            'cpu_cti_i': f'{prefix}_CTI', 'cpu_bte_i': f'{prefix}_BTE',
            'cpu_dat_i_o': f'{prefix}_DAT_MISO',
            'cpu_ack_o': f'{prefix}_ACK', 'cpu_err_o': f'{prefix}_ERR',
            'wb_cyc_o': f'{target}_cyc', 'wb_stb_o': f'{target}_stb',
            'wb_we_o': f'{target}_we', 'wb_sel_o': f'{target}_sel',
            'wb_adr_o': f'{target}_addr', 'wb_dat_o': f'{target}_wdata',
            'wb_dat_i': f'{target}_rdata', 'wb_ack_i': f'{target}_ack',
            'wb_err_i': f'{target}_err',
        }
        assert len(rows) == len(wired)
        assert set(wired) == set(expected) | {'clk', 'reset', 'sink_quiesced_i'}
        assert all(wired.get(port) == signal for port, signal in expected.items())
        assert wired['clk'] == 'clk' and wired['reset'] == 'reset'
        assert wired['sink_quiesced_i'] == "1'b1"

    mem = next(int(line.split()[1]) * 1024 for line in
               Path('/proc/meminfo').read_text().splitlines()
               if line.startswith('MemAvailable:'))
    assert mem >= 12 * 1024**3 and shutil.disk_usage(tmp_path).free >= 4 * 1024**3
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    argv = ['/usr/bin/verilator', '--binary', '--timing', '-j', '1',
            '-Wno-fatal', '--top-module', 'tb', '--Mdir', str(obj),
            str(bench), str(VEX), str(ENDPOINT)]
    compile_result = subprocess.run(argv, capture_output=True, text=True,
                                    timeout=180, check=False)
    assert compile_result.returncode == 0, compile_result.stderr
    run = subprocess.run([str(obj / 'Vtb')], capture_output=True, text=True,
                         timeout=15, check=False)
    assert run.returncode == 0, run.stdout + run.stderr
    assert 'VEX_CACHE_LINE_PASS' in run.stdout
    for path, expected in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, path
