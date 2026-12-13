"""One public typed SV direct generation path with an independent lint oracle."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

import main
from core.contract_json import contract_to_json
from core.verilator_port_evidence import PortEvidence
from core.interface_plan import (
    ConnectionPlan, DirectBinding, EndpointPolicy, InterfaceSpec,
    OptionalInputTieOff, PortSpec, UnusedOptionalOutput, validate_direct_plan,
)


_PAIRS = (
    ('clk_core', 'clk_i', 'input', 1, 'clock'),
    ('rst_core', 'rst_i', 'input', 1, 'reset'),
    ('core_cyc', 'cyc_o', 'output', 1, 'unified'),
    ('core_stb', 'stb_o', 'output', 1, 'unified'),
    ('core_we', 'we_o', 'output', 1, 'unified'),
    ('core_sel', 'sel_o', 'output', 4, 'unified'),
    ('core_addr', 'addr_o', 'output', 32, 'unified'),
    ('core_data_out', 'wdata_o', 'output', 32, 'unified'),
    ('core_ack', 'ack_i', 'input', 1, 'unified'),
    ('core_data_in', 'rdata_i', 'input', 32, 'unified'),
)

_SOURCE = """`timescale 1ns / 1ps
module tiny_wb_cpu (
    input logic clk_i,
    input logic rst_i,
    output logic cyc_o,
    output logic stb_o,
    output logic we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o,
    output logic [31:0] wdata_o,
    input logic ack_i,
    input logic [31:0] rdata_i
);
    assign cyc_o = clk_i & ~rst_i & ~ack_i;
    assign stb_o = cyc_o;
    assign we_o = 1'b0;
    assign sel_o = 4'hf;
    assign addr_o = rdata_i;
    assign wdata_o = rdata_i;
endmodule
"""


def _inputs(tmp_path):
    source_root = tmp_path / 'source'
    source_root.mkdir()
    source = source_root / 'cpu.sv'
    source.write_text(_SOURCE)
    config_root = tmp_path / 'config'
    config_root.mkdir()
    (config_root / 'tiny.json').write_text(json.dumps({
        'files': ['cpu.sv'], 'top_module': 'tiny_wb_cpu',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
    }))
    wrapper = InterfaceSpec('interface-spec/v1', 'wishbone-classic', tuple(
        PortSpec(signal, direction, width, role)
        for signal, _, direction, width, role in _PAIRS
    ))
    plan = ConnectionPlan('connection-plan/v1', tuple(
        DirectBinding(signal, port) for signal, port, _, _, _ in _PAIRS
    ))
    selection = main.TypedSVDirectSelection(
        roles={port: role for _, port, _, _, role in _PAIRS},
        wrapper_spec=wrapper, plan=plan,
        expected_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    return config_root, source_root, selection


def _build(tmp_path, config_root, source_root, selection):
    main.build_wrapper(
        config=str(config_root), processor='tiny', context=10, model='unused',
        processor_path=str(source_root), output=str(tmp_path / 'output'),
        convert=False, format=False, typed_sv_direct=selection,
    )


@pytest.mark.skipif(shutil.which('verilator') is None, reason='Verilator unavailable')
def test_public_typed_direct_observes_renders_lints_and_promotes(tmp_path):
    config_root, source_root, selection = _inputs(tmp_path)
    _build(tmp_path, config_root, source_root, selection)
    candidate = tmp_path / 'output' / 'tiny.sv'
    text = candidate.read_text()
    assert '.clk_i (clk_core)' in text
    assert '.addr_o (core_addr)' in text
    assert '.ack_i (core_ack)' in text
    assert 'module processorci_top' in text


def test_public_typed_direct_rejects_bad_pin_and_ambiguous_plan(tmp_path):
    config_root, source_root, selection = _inputs(tmp_path)
    output = tmp_path / 'output'
    output.mkdir()
    known_good = output / 'tiny.sv'
    known_good.write_text('known good\n')
    with pytest.raises(ValueError, match='SHA-256 pin mismatch'):
        _build(tmp_path, config_root, source_root,
               replace(selection, expected_source_sha256='0' * 64))
    assert known_good.read_text() == 'known good\n'

    config_file = config_root / 'tiny.json'
    original = config_file.read_text()
    config_file.write_text(original.replace('"files":', '"files": ["cpu.sv"], "files":', 1))
    with pytest.raises(ValueError, match='duplicate config key'):
        _build(tmp_path, config_root, source_root, selection)
    assert known_good.read_text() == 'known good\n'
    config_file.write_text(original)

    duplicate = replace(selection.plan, bindings=(
        *selection.plan.bindings, selection.plan.bindings[0],
    ))
    issues = validate_direct_plan(
        InterfaceSpec('interface-spec/v1', 'wishbone-classic', tuple(
            PortSpec(port, direction, width, role)
            for _, port, direction, width, role in _PAIRS
        )), selection.wrapper_spec, duplicate,
    )
    assert {'duplicate_core_port', 'duplicate_wrapper_signal'} <= {
        issue.code for issue in issues
    }
    with pytest.raises(ValueError, match='duplicate_core_port|duplicate_wrapper_signal'):
        _build(tmp_path, config_root, source_root,
               replace(selection, plan=duplicate))
    assert known_good.read_text() == 'known good\n'


def test_public_typed_direct_rejects_conflicting_route_before_config(tmp_path):
    _, source_root, selection = _inputs(tmp_path)
    with pytest.raises(ValueError, match='conflicts'):
        main.build_wrapper(
            config=str(tmp_path / 'missing'), processor='tiny', context=10,
            model='unused', processor_path=str(source_root),
            output=str(tmp_path / 'output'), convert=False, format=False,
            strict_mapping=True, typed_sv_direct=selection,
        )
    assert not (tmp_path / 'output').exists()


def _pico_inputs(tmp_path):
    pinned = Path('/home/gabcro/Code/Processor_CI/RV-Bench/cores/picorv32/picorv32.v')
    source_root = tmp_path / 'source'
    source_root.mkdir()
    source = source_root / 'picorv32.v'
    source.write_bytes(pinned.read_bytes())
    source_pin = '0836050971b3c6cdd28ac3b1e5719a67fb645161912bef1e472e63995ceb0622'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_pin
    config_root = tmp_path / 'config'
    config_root.mkdir()
    (config_root / 'pico.json').write_text(json.dumps({
        'files': ['picorv32.v'], 'top_module': 'picorv32_wb',
        'interface': {'bus_type': 'Wishbone', 'memory_interface': 'Single'},
    }))
    bindings = {
        'clk_core': 'wb_clk_i', 'rst_core': 'wb_rst_i',
        'core_cyc': 'wbm_cyc_o', 'core_stb': 'wbm_stb_o',
        'core_we': 'wbm_we_o', 'core_sel': 'wbm_sel_o',
        'core_addr': 'wbm_adr_o', 'core_data_out': 'wbm_dat_o',
        'core_ack': 'wbm_ack_i', 'core_data_in': 'wbm_dat_i',
    }
    extra_inputs = (('pcpi_wr', 1), ('pcpi_rd', 32), ('pcpi_wait', 1),
                    ('pcpi_ready', 1), ('irq', 32))
    extra_outputs = (('trap', 1), ('pcpi_valid', 1), ('pcpi_insn', 32),
                     ('pcpi_rs1', 32), ('pcpi_rs2', 32), ('eoi', 32),
                     ('trace_valid', 1), ('trace_data', 36), ('mem_instr', 1))
    roles = {port: next(spec.role for spec in main._TYPED_SV_SINGLE_WRAPPER_SPEC.ports
                        if spec.name == signal) for signal, port in bindings.items()}
    roles.update({name: 'other' for name, _ in (*extra_inputs, *extra_outputs)})
    parameters = {
        'ENABLE_COUNTERS': 1, 'ENABLE_COUNTERS64': 1,
        'ENABLE_REGS_16_31': 1, 'ENABLE_REGS_DUALPORT': 1,
        'TWO_STAGE_SHIFT': 1, 'BARREL_SHIFTER': 0,
        'TWO_CYCLE_COMPARE': 0, 'TWO_CYCLE_ALU': 0,
        'COMPRESSED_ISA': 0, 'CATCH_MISALIGN': 1,
        'CATCH_ILLINSN': 1, 'ENABLE_PCPI': 0,
        'ENABLE_MUL': 0, 'ENABLE_FAST_MUL': 0,
        'ENABLE_DIV': 0, 'ENABLE_IRQ': 0,
        'ENABLE_IRQ_QREGS': 1, 'ENABLE_IRQ_TIMER': 1,
        'ENABLE_TRACE': 0, 'REGS_INIT_ZERO': 0,
        'MASKED_IRQ': 0, 'LATCHED_IRQ': 0xffffffff,
        'PROGADDR_RESET': 0, 'PROGADDR_IRQ': 0x10,
        'STACKADDR': 0xffffffff,
    }
    policy = EndpointPolicy(
        'endpoint-policy/v1',
        tuple(OptionalInputTieOff(name, width, 0) for name, width in extra_inputs),
        tuple(UnusedOptionalOutput(name, width) for name, width in extra_outputs),
    )
    selection = main.TypedSVDirectSelection(
        roles, main._TYPED_SV_SINGLE_WRAPPER_SPEC,
        ConnectionPlan('connection-plan/v1', tuple(
            DirectBinding(signal, port) for signal, port in bindings.items())),
        source_pin, parameters, policy,
    )
    return config_root, source_root, selection, parameters, policy


@pytest.mark.skipif(shutil.which('verilator') is None, reason='Verilator unavailable')
def test_public_typed_pinned_pico_explicit_plan_lints_and_rejects_incomplete_selection(tmp_path):
    config_root, source_root, selection, parameters, policy = _pico_inputs(tmp_path)

    def build(candidate):
        main.build_wrapper(str(config_root), 'pico', 0, 'unused', str(source_root),
                           str(tmp_path / 'output'), False, False,
                           typed_sv_direct=candidate)

    build(selection)
    wrapper = tmp_path / 'output' / 'pico.sv'
    generated = wrapper.read_bytes()
    assert b'.wbm_adr_o (core_addr)' in generated
    assert b'.pcpi_wr (1\'d0)' in generated
    assert b'.pcpi_valid ()' in generated
    assert b'.STACKADDR(4294967295)' in generated

    with pytest.raises(ValueError, match='explicit parameters and endpoint policy'):
        build(replace(selection, parameter_overrides=None))
    with pytest.raises(ValueError, match='explicit parameters and endpoint policy'):
        build(replace(selection, endpoint_policy=None))
    with pytest.raises(ValueError, match='one selected SV source'):
        build(replace(selection, expected_source_sha256='0' * 64))
    with pytest.raises(ValueError, match='exactly 25 explicit'):
        build(replace(selection, parameter_overrides={key: value for key, value
              in parameters.items() if key != 'STACKADDR'}))
    with pytest.raises(ValueError, match='unhandled_core_port|Unbound core ports'):
        build(replace(selection, endpoint_policy=replace(
            policy, unused_outputs=policy.unused_outputs[:-1])))
    assert wrapper.read_bytes() == generated


_PICO_FETCH_BENCH = r'''`timescale 1ns / 1ps
module tb;
    logic sys_clk = 0, rst_n = 0;
    logic core_cyc, core_stb, core_we, core_ack = 0;
    logic [3:0] core_sel;
    logic [31:0] core_addr, core_data_out, core_data_in = 32'h00000013;
    processorci_top dut (.*);

    int requests = 0, acks = 0, held = 0, post = 0;
    logic pending = 0, sent_ack = 0;
    logic [31:0] held_addr = 0, held_data = 0;
    logic [3:0] held_sel = 0;
    logic held_we = 0;

    always #5 sys_clk = ~sys_clk;
    always @(negedge sys_clk) begin
        if (!rst_n) begin
            core_ack = 0;
            pending = 0;
            sent_ack = 0;
            held = 0;
        end else if (acks >= 2) begin
            core_ack = 0;
            if (core_cyc && core_stb && (core_addr == 0 || core_addr == 4))
                $fatal(1, "duplicate completed fetch address %h", core_addr);
            post++;
            if (post == 8) begin
                if (requests != 2 || acks != 2)
                    $fatal(1, "request/ACK totals changed");
                $display("P2B_PICO_TYPED_FETCH_PASS requests=2 acks=2 addresses=0,4 held=2,2");
                $finish;
            end
        end else if (core_cyc && core_stb) begin
            core_ack = 0;
            if (!pending) begin
                held_addr = core_addr;
                held_data = core_data_out;
                held_sel = core_sel;
                held_we = core_we;
                pending = 1;
                sent_ack = 0;
                held = 0;
                if (core_addr !== (requests == 0 ? 32'd0 : 32'd4))
                    $fatal(1, "unexpected fetch address %h at request %0d", core_addr, requests);
                requests++;
            end
            if (core_addr !== held_addr || core_data_out !== held_data ||
                core_sel !== held_sel || core_we !== held_we || core_we !== 1'b0)
                $fatal(1, "held request changed");
            held++;
            if (held > 2) $fatal(1, "request remained active beyond delayed ACK");
            if (held == 2) begin
                core_data_in = 32'h00000013; // addi x0,x0,0
                core_ack = 1;
                sent_ack = 1;
            end
        end else begin
            core_ack = 0;
            if (pending && !sent_ack)
                $fatal(1, "request withdrew before independent ACK");
            pending = 0;
            sent_ack = 0;
            held = 0;
        end
    end
    always @(posedge sys_clk) begin
        if (rst_n && core_ack) begin
            if (!pending || !core_cyc || !core_stb || held != 2)
                $fatal(1, "ACK without accepted stable request");
            acks <= acks + 1;
        end
    end
    initial begin
        repeat (3) @(negedge sys_clk); // reset spans three rising edges
        rst_n = 1;
        repeat (200) @(negedge sys_clk);
        $fatal(1, "bounded fetch watchdog requests=%0d acks=%0d", requests, acks);
    end
endmodule
'''


@pytest.mark.skipif(os.environ.get('RUN_P2B_PICO_TYPED') != '1',
                    reason='one coordinated real PicoRV32 public typed runtime run')
def test_public_typed_pico_two_delayed_fetches(tmp_path):
    available = re.search(r'^MemAvailable:\s+(\d+)',
                          Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    config_root, source_root, selection, _, _ = _pico_inputs(tmp_path)
    source = source_root / 'picorv32.v'
    config = config_root / 'pico.json'
    source_pin = hashlib.sha256(source.read_bytes()).hexdigest()
    config_pin = hashlib.sha256(config.read_bytes()).hexdigest()
    plan_pin = hashlib.sha256(contract_to_json(selection.plan)).hexdigest()
    assert source_pin == selection.expected_source_sha256
    main.build_wrapper(str(config_root), 'pico', 0, 'unused', str(source_root),
                       str(tmp_path / 'output'), False, False,
                       typed_sv_direct=selection)
    wrapper = tmp_path / 'output' / 'pico.sv'
    wrapper_pin = hashlib.sha256(wrapper.read_bytes()).hexdigest()
    bench = tmp_path / 'tb.sv'
    bench.write_text(_PICO_FETCH_BENCH)
    obj = tmp_path / 'obj'
    compile_metrics = tmp_path / 'compile.time'
    build_argv = ['/usr/bin/time', '-v', '-o', str(compile_metrics),
                  shutil.which('verilator'), '--binary', '--timing', '-j', '1',
                  '--top-module', 'tb', '-Wno-fatal', '-DSIMULATION',
                  '--Mdir', str(obj), str(bench), str(source), str(wrapper)]
    build = subprocess.run(build_argv, capture_output=True, text=True, timeout=120)
    assert build.returncode == 0, (build_argv, build.stdout[-1200:], build.stderr[-1200:])
    run_metrics = tmp_path / 'run.time'
    run_argv = ['/usr/bin/time', '-v', '-o', str(run_metrics), str(obj / 'Vtb')]
    run = subprocess.run(run_argv, capture_output=True, text=True, timeout=10)
    assert run.returncode == 0, (run_argv, run.stdout[-1200:], run.stderr[-1200:])
    marker = 'P2B_PICO_TYPED_FETCH_PASS requests=2 acks=2 addresses=0,4 held=2,2'
    assert marker in run.stdout
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_pin
    assert hashlib.sha256(config.read_bytes()).hexdigest() == config_pin
    assert hashlib.sha256(contract_to_json(selection.plan)).hexdigest() == plan_pin
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == wrapper_pin
    scratch = sum(path.stat().st_size for path in tmp_path.rglob('*') if path.is_file())
    print(f'{marker} source={source_pin} config={config_pin} plan={plan_pin} '
          f'wrapper={wrapper_pin} scratch={scratch} '
          f'compile_rss={re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", compile_metrics.read_text()).group(1)} '
          f'run_rss={re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", run_metrics.read_text()).group(1)}')


_PICO_DATA_BENCH = r'''`timescale 1ns / 1ps
module tb;
    logic sys_clk = 0, rst_n = 0;
    logic core_cyc, core_stb, core_we, core_ack = 0;
    logic [3:0] core_sel;
    logic [31:0] core_addr, core_data_out, core_data_in = 0;
    logic [31:0] mem [0:127];
    processorci_top dut (.*);

    int fetches = 0, data_events = 0, requests = 0, acks = 0;
    int held = 0, post = 0;
    logic pending = 0, sent_ack = 0, final_accepted = 0;
    logic [31:0] held_addr = 0, held_data = 0;
    logic [3:0] held_sel = 0;
    logic held_we = 0;

    initial begin
        for (int i = 0; i < 128; i++) mem[i] = 0;
        mem[0] = 32'h10000093; // addi x1,x0,0x100
        mem[1] = 32'h0000a103; // lw x2,0(x1)
        mem[2] = 32'h0020a223; // sw x2,4(x1)
        mem[3] = 32'h0040a183; // lw x3,4(x1)
        mem[4] = 32'h02302e23; // sw x3,0x3c(x0)
        mem[5] = 32'h0e302e23; // sw x3,0xfc(x0)
        mem[6] = 32'h0fc02203; // lw x4,0xfc(x0)
        mem[7] = 32'h0000006f; // jal x0,0
        mem[64] = 5;
    end
    always #5 sys_clk = ~sys_clk;
    always @(negedge sys_clk) begin
        if (!rst_n) begin
            core_ack = 0;
            pending = 0;
            sent_ack = 0;
            held = 0;
        end else if (final_accepted) begin
            core_ack = 0;
            if (core_cyc && core_stb && core_we)
                $fatal(1, "write after final accepted store");
            post++;
            if (post == 4) begin
                if (fetches < 8 || data_events != 6 || mem[65] != 5 || mem[15] != 5 || mem[63] != 5)
                    $fatal(1, "terminal backing mismatch fetches=%0d data=%0d m104=%h m03c=%h m0fc=%h",
                           fetches, data_events, mem[65], mem[15], mem[63]);
                $display("P2B_PICO_TYPED_DATA_PASS fetches=%0d data=6 requests=%0d acks=%0d m104=5 m03c=5 m0fc=5 held=2", fetches, requests, acks);
                $finish;
            end
        end else if (core_cyc && core_stb) begin
            core_ack = 0;
            if (!pending) begin
                if (core_addr[1:0] != 0 || core_addr > 32'h1fc)
                    $fatal(1, "unaligned or out-of-range request %h", core_addr);
                held_addr = core_addr;
                held_data = core_data_out;
                held_sel = core_sel;
                held_we = core_we;
                pending = 1;
                sent_ack = 0;
                held = 0;
                requests++;
                if (!core_we && core_addr <= 32'h1c) begin
                    if (fetches < 8) begin
                        if (core_addr !== 4 * fetches)
                            $fatal(1, "fetch order mismatch index=%0d address=%h", fetches, core_addr);
                        fetches++;
                    end else if (core_addr !== 32'h1c)
                        $fatal(1, "post-program fetch address %h", core_addr);
                end else begin
                    case (data_events)
                        0: if (core_we !== 0 || core_addr !== 32'h100) $fatal(1, "expected read 0x100");
                        1: if (core_we !== 1 || core_addr !== 32'h104 || core_data_out !== 5 || core_sel !== 4'hf) $fatal(1, "expected full write 0x104=5");
                        2: if (core_we !== 0 || core_addr !== 32'h104) $fatal(1, "expected read 0x104");
                        3: if (core_we !== 1 || core_addr !== 32'h3c || core_data_out !== 5 || core_sel !== 4'hf) $fatal(1, "expected full signature store 0x3c=5");
                        4: if (core_we !== 1 || core_addr !== 32'hfc || core_data_out !== 5 || core_sel !== 4'hf) $fatal(1, "expected full final-state store 0xfc=5");
                        5: if (core_we !== 0 || core_addr !== 32'hfc) $fatal(1, "expected final-state read 0xfc");
                        default: $fatal(1, "extra data request %h", core_addr);
                    endcase
                    data_events++;
                end
            end
            if (core_addr !== held_addr || core_data_out !== held_data ||
                core_sel !== held_sel || core_we !== held_we)
                $fatal(1, "held request changed");
            held++;
            if (held > 2) $fatal(1, "request remained active beyond delayed ACK");
            if (held == 2) begin
                core_data_in = mem[held_addr >> 2];
                core_ack = 1;
                sent_ack = 1;
            end
        end else begin
            core_ack = 0;
            if (pending && !sent_ack)
                $fatal(1, "request withdrew before independent ACK");
            pending = 0;
            sent_ack = 0;
            held = 0;
        end
    end
    always @(posedge sys_clk) begin
        if (rst_n && core_ack) begin
            if (!pending || !core_cyc || !core_stb || held != 2)
                $fatal(1, "ACK without accepted stable request");
            acks <= acks + 1;
            if (held_we) begin
                if (held_sel !== 4'hf) $fatal(1, "unsupported partial write mask");
                mem[held_addr >> 2] <= held_data;
            end else if (core_data_in !== mem[held_addr >> 2])
                $fatal(1, "read response mismatch");
            else if (held_addr == 32'hfc) final_accepted <= 1;
        end
    end
    initial begin
        repeat (3) @(negedge sys_clk);
        rst_n = 1;
        repeat (500) @(negedge sys_clk);
        $fatal(1, "bounded program watchdog fetches=%0d data=%0d requests=%0d acks=%0d", fetches, data_events, requests, acks);
    end
endmodule
'''


@pytest.mark.skipif(os.environ.get('RUN_P2B_PICO_DATA') != '1',
                    reason='one coordinated public PicoRV32 data-program runtime run')
def test_public_typed_pico_response_aware_data_program(tmp_path):
    available = re.search(r'^MemAvailable:\s+(\d+)',
                          Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    config_root, source_root, selection, _, _ = _pico_inputs(tmp_path)
    source = source_root / 'picorv32.v'
    config = config_root / 'pico.json'
    pins = {
        'source': hashlib.sha256(source.read_bytes()).hexdigest(),
        'config': hashlib.sha256(config.read_bytes()).hexdigest(),
        'plan': hashlib.sha256(contract_to_json(selection.plan)).hexdigest(),
    }
    assert pins['source'] == selection.expected_source_sha256
    main.build_wrapper(str(config_root), 'pico', 0, 'unused', str(source_root),
                       str(tmp_path / 'output'), False, False,
                       typed_sv_direct=selection)
    wrapper = tmp_path / 'output' / 'pico.sv'
    pins['wrapper'] = hashlib.sha256(wrapper.read_bytes()).hexdigest()
    bench = tmp_path / 'tb.sv'
    bench.write_text(_PICO_DATA_BENCH)
    pins['bench'] = hashlib.sha256(bench.read_bytes()).hexdigest()
    obj = tmp_path / 'obj'
    compile_metrics = tmp_path / 'compile.time'
    build_argv = ['/usr/bin/time', '-v', '-o', str(compile_metrics),
                  shutil.which('verilator'), '--binary', '--timing', '-j', '1',
                  '--top-module', 'tb', '-Wno-fatal', '-DSIMULATION',
                  '--Mdir', str(obj), str(bench), str(source), str(wrapper)]
    build = subprocess.run(build_argv, capture_output=True, text=True, timeout=120)
    assert build.returncode == 0, (build_argv, build.stdout[-1200:], build.stderr[-1200:])
    run_metrics = tmp_path / 'run.time'
    run_argv = ['/usr/bin/time', '-v', '-o', str(run_metrics), str(obj / 'Vtb')]
    run = subprocess.run(run_argv, capture_output=True, text=True, timeout=15)
    assert run.returncode == 0, (run_argv, run.stdout[-1200:], run.stderr[-1200:])
    marker = 'P2B_PICO_TYPED_DATA_PASS'
    assert marker in run.stdout
    assert hashlib.sha256(source.read_bytes()).hexdigest() == pins['source']
    assert hashlib.sha256(config.read_bytes()).hexdigest() == pins['config']
    assert hashlib.sha256(contract_to_json(selection.plan)).hexdigest() == pins['plan']
    assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == pins['wrapper']
    scratch = sum(path.stat().st_size for path in tmp_path.rglob('*') if path.is_file())
    print(f'{marker} pins={json.dumps(pins, sort_keys=True)} scratch={scratch} '
          f'compile_rss={re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", compile_metrics.read_text()).group(1)} '
          f'run_rss={re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", run_metrics.read_text()).group(1)}')


def test_public_typed_direct_rejects_include_before_observation(tmp_path, monkeypatch):
    config_root, source_root, selection = _inputs(tmp_path)
    output = tmp_path / 'output'
    output.mkdir()
    known_good = output / 'tiny.sv'
    known_good.write_bytes(b'known good\n')
    source = source_root / 'cpu.sv'
    source_bytes = b'`include "untracked.vh"\n' + source.read_bytes()
    source.write_bytes(source_bytes)
    selected = replace(selection, expected_source_sha256=hashlib.sha256(source_bytes).hexdigest())

    def unexpected_observation(*args, **kwargs):
        raise AssertionError('Verilator observation must not start for an include-bearing source')

    monkeypatch.setattr(main, 'render_checked_sv_instance', unexpected_observation)
    with pytest.raises(ValueError, match='rejects include directives'):
        _build(tmp_path, config_root, source_root, selected)
    assert known_good.read_bytes() == b'known good\n'


def test_public_typed_direct_rejects_unclassified_role_or_incomplete_bus_before_staging(
        tmp_path, monkeypatch):
    # This is a pure public-route admission control; the real observation and
    # lint path is checked by the positive test above.
    config_root, source_root, selection = _inputs(tmp_path)
    source = source_root / 'cpu.sv'
    output = tmp_path / 'output'
    output.mkdir()
    known_good = output / 'tiny.sv'
    known_good.write_bytes(b'known good\n')
    ports = tuple(PortSpec(port, direction, width, 'other')
                  for _, port, direction, width, _ in _PAIRS)

    def observed(selected):
        return PortEvidence('ok', 'pure admission shape',
                            InterfaceSpec('interface-spec/v1', 'unclassified', selected),
                            ('verilator', str(source.resolve())),
                            ((str(source.resolve()), selection.expected_source_sha256),))

    monkeypatch.setattr(main, 'observe_sv_top', lambda *args, **kwargs: observed(ports))
    wrong_roles = {**selection.roles, 'cyc_o': 'instruction'}
    with pytest.raises(ValueError, match='protocol/topology admission failed'):
        _build(tmp_path, config_root, source_root, replace(selection, roles=wrong_roles))
    assert known_good.read_bytes() == b'known good\n'

    monkeypatch.setattr(main, 'observe_sv_top', lambda *args, **kwargs: observed(
        tuple(port for port in ports if port.name != 'ack_i')))
    with pytest.raises(ValueError, match='protocol/topology admission failed'):
        _build(tmp_path, config_root, source_root, selection)
    assert known_good.read_bytes() == b'known good\n'


_RUNTIME_SOURCE = """`timescale 1ns / 1ps
module tiny_wb_cpu (
    input logic clk_i, input logic rst_i,
    output logic cyc_o, output logic stb_o, output logic we_o,
    output logic [3:0] sel_o,
    output logic [31:0] addr_o, output logic [31:0] wdata_o,
    input logic ack_i, input logic [31:0] rdata_i
);
    logic active, done;
    logic [31:0] captured;
    always_ff @(posedge clk_i) begin
        if (rst_i) begin
            active <= 1'b1; done <= 1'b0; captured <= 32'b0;
        end else if (active && ack_i) begin
            captured <= rdata_i; active <= 1'b0; done <= 1'b1;
        end
    end
    assign cyc_o = active;
    assign stb_o = active;
    assign we_o = 1'b0;
    assign sel_o = 4'hf;
    assign addr_o = 32'h00000040;
    assign wdata_o = 32'b0;
endmodule
"""

_RUNTIME_BENCH = """`timescale 1ns / 1ps
module tb;
    logic sys_clk = 0, rst_n = 0;
    logic core_cyc, core_stb, core_we, core_ack = 0;
    logic [3:0] core_sel;
    logic [31:0] core_addr, core_data_out, core_data_in = 32'h1234abcd;
    int request_count = 0, ack_count = 0, held_samples = 0;
    processorci_top dut (.*);

    // The sink observes the generated wrapper, then returns ACK only after
    // two stable request samples. The source core never controls this delay.
    always @(negedge sys_clk) begin
        if (rst_n && core_cyc && core_stb) begin
            if (core_we !== 1'b0 || core_sel !== 4'hf ||
                core_addr !== 32'h00000040 || core_data_out !== 32'b0)
                $fatal(1, "request fields changed while held");
            if (held_samples == 0) request_count++;
            if (held_samples >= 2) $fatal(1, "duplicate held request");
            held_samples++;
            core_ack = (held_samples == 2);
        end else begin
            core_ack = 0;
        end
    end
    always @(posedge sys_clk) begin
        if (rst_n && core_ack) begin
            if (!core_cyc || !core_stb || held_samples != 2)
                $fatal(1, "ACK without stable request");
            ack_count <= ack_count + 1;
        end
    end
    task automatic tick;
        #5 sys_clk = 1;
        #1 sys_clk = 0;
        #4;
    endtask
    initial begin
        tick(); // reset edge
        rst_n = 1;
        tick(); tick(); tick();
        if (request_count != 1 || ack_count != 1 || held_samples != 2 ||
            !dut.u_instancia.done ||
            dut.u_instancia.captured !== 32'h1234abcd)
            $fatal(1, "typed direct read/response mismatch");
        core_data_in = 32'hdeadbeef;
        tick(); tick();
        if (request_count != 1 || ack_count != 1 || core_cyc !== 1'b0 ||
            core_stb !== 1'b0 || core_ack !== 1'b0 ||
            dut.u_instancia.captured !== 32'h1234abcd)
            $fatal(1, "duplicate request or unstable consumed response");
        $display("P2B_TYPED_SV_RUNTIME_PASS requests=1 acks=1 held=2 captured=1234abcd");
        $finish;
    end
    initial begin #200 $fatal(1, "bounded watchdog"); end
endmodule
"""


@pytest.mark.skipif(shutil.which('verilator') is None, reason='Verilator unavailable')
def test_public_typed_direct_delayed_ack_runtime(tmp_path):
    available = re.search(r'^MemAvailable:\s+(\d+)',
                          Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    config_root, source_root, selection = _inputs(tmp_path)
    source = source_root / 'cpu.sv'
    source.write_text(_RUNTIME_SOURCE)
    selection = replace(selection,
                        expected_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    _build(tmp_path, config_root, source_root, selection)
    candidate = tmp_path / 'output' / 'tiny.sv'
    bench = tmp_path / 'tb.sv'
    bench.write_text(_RUNTIME_BENCH)
    obj = tmp_path / 'obj'
    compile_metrics = tmp_path / 'compile.time'
    build_argv = ['/usr/bin/time', '-v', '-o', str(compile_metrics),
                  shutil.which('verilator'), '--binary', '--timing', '-j', '1',
                  '--top-module', 'tb', '--Wno-fatal', '-DSIMULATION',
                  '--Mdir', str(obj), str(bench), str(source), str(candidate)]
    build = subprocess.run(build_argv, capture_output=True, text=True, timeout=120)
    assert build.returncode == 0, (build_argv, build.stdout[-1200:], build.stderr[-1200:])
    run_metrics = tmp_path / 'run.time'
    run_argv = ['/usr/bin/time', '-v', '-o', str(run_metrics), str(obj / 'Vtb')]
    run = subprocess.run(run_argv, capture_output=True, text=True, timeout=10)
    assert run.returncode == 0, (run_argv, run.stdout, run.stderr)
    marker = 'P2B_TYPED_SV_RUNTIME_PASS requests=1 acks=1 held=2 captured=1234abcd'
    assert marker in run.stdout
    scratch_bytes = sum(path.stat().st_size for path in tmp_path.rglob('*') if path.is_file())
    print(f'{marker} source_sha256={selection.expected_source_sha256} '
          f'candidate_sha256={hashlib.sha256(candidate.read_bytes()).hexdigest()} '
          f'scratch_bytes={scratch_bytes} '
          f'compile_max_rss={re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", compile_metrics.read_text()).group(1)} '
          f'run_max_rss={re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", run_metrics.read_text()).group(1)}')
