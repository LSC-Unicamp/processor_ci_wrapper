"""Selected SV dual bundled Memory cancellation across a sub-cycle reset."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from core import hdl_process
from test_p4a_axi4lite_public_sv_dual_active import CORE, PORTS
from test_p4a_axi4lite_public_sv_dual_error import LEGACY_DUAL_SHA256
from test_p4a_axi4lite_public_sv_dual_optin import _render


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653',
    'core/hdl_process.py': '3d2dbf3afd80c8138a073df88eff12d7939e4fe4a3cdeec556e2f93acdbed23e',
    'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
    'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
    'internal/axi4lite_to_wishbone.sv': 'b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a',
}


BENCH = r'''module tb;
  logic clk = 0, cancel_n = 1;
  logic cyc = 0, stb = 0, we = 0;
  logic [3:0] sel = 4'hF;
  logic [31:0] addr = 0, data_i = 0;
  logic [31:0] legacy_data, canceled_data;
  logic legacy_ack, canceled_ack;
  Memory #(.ACK_DELAY_CYCLES(3)) legacy (
    .clk(clk), .cyc_i(cyc), .stb_i(stb), .we_i(we),
    .sel_i(sel), .addr_i(addr), .data_i(data_i),
    .data_o(legacy_data), .ack_o(legacy_ack)
  );
  Memory #(.ACK_DELAY_CYCLES(3), .CANCEL_ON_RESET(1'b1)) selected (
    .clk(clk), .cyc_i(cyc), .stb_i(stb), .we_i(we),
    .sel_i(sel), .addr_i(addr), .data_i(data_i),
    .data_o(canceled_data), .ack_o(canceled_ack), .cancel_n(cancel_n)
  );

  task automatic tick;
    #5 clk = 1;
    #1;
    #4 clk = 0;
    #1;
  endtask
  initial begin
    #130 $fatal(1, "bounded watchdog");
  end
  initial begin
    legacy.memory[4] = 32'hA1A2A3A4;
    legacy.memory[8] = 32'hB1B2B3B4;
    selected.memory[4] = 32'hA1A2A3A4;
    selected.memory[8] = 32'hB1B2B3B4;
    cancel_n = 0;
    #1;
    cancel_n = 1;
    cyc = 1; stb = 1; we = 1; addr = 32'h10; data_i = 32'hDEADBEEF;
    tick(); // both capture the old write at edge N
    if (legacy_ack || canceled_ack) $fatal(1, "old request ACKed too soon");
    tick(); // old countdown reaches two
    tick(); // old countdown reaches one; ACK is ready but not consumed
    if (!legacy_ack || !canceled_ack) $fatal(1, "old pending request was not at ACK edge");

    // Entire withdrawal/reset pulse occurs between Memory clock edges.
    cyc = 0; stb = 0; cancel_n = 0;
    #1;
    if (legacy_ack || canceled_ack) $fatal(1, "ACK survived request withdrawal");
    cancel_n = 1;
    cyc = 1; stb = 1; we = 0; addr = 32'h20; // fresh read
    #1;
    if (!legacy_ack || canceled_ack)
      $fatal(1, "old ACK did not alias immediately on fresh request");
    $display("OLD_ALIAS_WITNESS old_ack=1 selected_ack=0");
    tick(); // legacy commits old write; selected captures fresh read
    if (legacy.memory[4] != 32'hDEADBEEF || selected.memory[4] != 32'hA1A2A3A4 ||
        legacy_ack || canceled_ack)
      $fatal(1, "selected sink committed canceled write or ACKed early");
    tick(); // selected fresh countdown reaches two
    if (canceled_ack) $fatal(1, "selected fresh read ACKed early");
    tick(); // selected fresh countdown reaches one
    if (!canceled_ack || canceled_data != 32'hB1B2B3B4 ||
        selected.memory[4] != 32'hA1A2A3A4)
      $fatal(1, "selected fresh ACK timing/data mismatch");
    $display("SELECTED_FRESH_ACK_PASS old_write=0 selected_ack=1 fresh_data=%h", canceled_data);
    cyc = 0; stb = 0;
    #1;
    if (legacy_ack || canceled_ack) $fatal(1, "ACK stayed high after withdrawal");
    $finish;
  end
endmodule
'''


def _selected_wrapper(root: Path) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True); config.mkdir()
    core = source / 'core.sv'
    core.write_text(CORE)
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True},
        'connections': {name: name for name in PORTS},
    }))
    with mock.patch.object(main, 'process_verilog', return_value=(
            CORE, [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    assert validator.call_args.kwargs['sv_dual_bundled_sink_contract'] is True
    return core, output / 'fixture.sv'


def test_selected_validator_pins_bundled_sink_and_roles(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    base = {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual'}
    omitted = _render(tmp_path / 'omitted', base)
    explicit_false = _render(tmp_path / 'false', {**base, 'decoupled_write_opt_in': False})
    assert omitted == explicit_false
    assert hashlib.sha256(omitted).hexdigest() == LEGACY_DUAL_SHA256
    core, wrapper = _selected_wrapper(tmp_path / 'selected')
    with mock.patch.object(hdl_process, 'validate_wrapper_simulation',
                           return_value={'status': 'pass'}) as forwarded:
        assert hdl_process.simulate_to_check(
            'fixture', [str(core)], [], second_memory=True,
            sv_dual_bundled_sink_contract=True)
    assert forwarded.call_args.kwargs['sv_dual_bundled_sink_contract'] is True
    calls = []
    def stop_before_compile(argv, *args, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 1, '', 'bounded compile stop')
    with mock.patch.object(hdl_process, '_run_capture', side_effect=stop_before_compile):
        result = hdl_process.validate_wrapper_simulation(
            'fixture', [str(core)], [], wrapper_path=str(wrapper),
            second_memory=True, build_dir=tmp_path / 'selected_build',
            sv_dual_bundled_sink_contract=True)
    assert result['status'] == 'compile_error' and len(calls) == 1
    assert calls[0].count('-DWRAPPER_SV_DUAL_CANCEL_SINK') == 1
    top = (tmp_path / 'selected_build/verification_top.sv').read_text()
    memory = (tmp_path / 'selected_build/memory.sv').read_text()
    assert top.count('.CANCEL_ON_RESET (1\'b1)') == 2
    assert top.count('.cancel_n (rst_n)') == 2
    assert memory == (ROOT / 'internal/memory.sv').read_text()
    calls.clear()
    with mock.patch.object(hdl_process, '_run_capture', side_effect=stop_before_compile):
        default_result = hdl_process.validate_wrapper_simulation(
            'fixture', [str(core)], [], wrapper_path=str(wrapper),
            second_memory=True, build_dir=tmp_path / 'default_build')
    assert default_result['status'] == 'compile_error' and len(calls) == 1
    assert '-DWRAPPER_SV_DUAL_CANCEL_SINK' not in calls[0]
    changed = tmp_path / 'changed.sv'
    changed.write_text(wrapper.read_text().replace('.wb_ack_i             (core_ack)',
                                                    '.wb_ack_i             (data_mem_ack)', 1))
    with mock.patch.object(hdl_process, '_run_capture') as compile_call:
        try:
            hdl_process.validate_wrapper_simulation(
                'fixture', [str(core)], [], wrapper_path=str(changed),
                second_memory=True, build_dir=tmp_path / 'changed_build',
                sv_dual_bundled_sink_contract=True)
        except ValueError as exc:
            assert 'role changed' in str(exc)
        else:
            raise AssertionError('cross-role ACK was admitted')
        compile_call.assert_not_called()


def test_memory_short_reset_pulse_once(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    bench = tmp_path / 'tb.sv'
    bench.write_text(BENCH)
    obj = tmp_path / 'obj'
    argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
            '--top-module', 'tb', '--Mdir', str(obj), str(bench),
            str(ROOT / 'internal/memory.sv')]
    record = {'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(), 'calls': []}
    for index, command in enumerate((argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *command], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90 if index == 0 else 10)
        record['calls'].append({
            'argv': command, 'returncode': result.returncode,
            'time': metric.read_text().strip(), 'stdout': result.stdout[-6000:],
            'stderr': result.stderr[-3000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, (result.stdout, result.stderr)
    assert record['calls'][-1]['stdout'].count('OLD_ALIAS_WITNESS') == 1
    assert record['calls'][-1]['stdout'].count('SELECTED_FRESH_ACK_PASS') == 1
