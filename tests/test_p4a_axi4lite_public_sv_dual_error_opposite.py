"""Selected SV dual core-read/data-write delayed error ACK counterpart."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_dual_active import PORTS
from test_p4a_axi4lite_public_sv_dual_error import test_true_only_error_roles_width_and_legacy_bytes
from test_p4a_axi4lite_public_sv_dual_same_address import (
    replace_once, same_address_bench, same_address_core,
)


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': 'ebb3fae15b18d0b6bc5cafac12e9c774f4faa3b32059707c0916e5d4b8c0200c',
    'core/make_wrapper.py': 'd764633850c6a9e2c750345df68369dd3911570baef9d3ea89a9827e743b82f7',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': '1b94c0c656899d54c54500f77064c757e6fe526f82c92e8fd440a7e8096b5db7',
    'internal/axi4lite_to_wishbone.sv': 'b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a',
    'tests/test_p4a_axi4lite_public_sv_dual_same_address.py':
        'b66708af577426eb448efda8edb59d5dbc609b72696c068070607d0288c95e4a',
    'tests/test_p4a_axi4lite_public_sv_dual_error.py':
        'b6f7fed539d222fd1c75bec03b5e1f7cb9b878221ce64bfbec30db43f32ee026',
}


def opposite_core() -> str:
    source = same_address_core()
    for old, new in (
        ('int core_aw = 0, core_w = 0, core_b = 0;', 'int core_ar = 0, core_r = 0;'),
        ('assign AWVALID = (core_phase == 0);', 'assign AWVALID = 0;'),
        ('assign WVALID = (core_phase == 1);', 'assign WVALID = 0;'),
        ('assign BREADY = (core_phase == 4);', 'assign BREADY = 0;'),
        ('assign ARADDR = 0;', "assign ARADDR = 32'h00001040;"),
        ('assign ARVALID = 0;', 'assign ARVALID = (core_phase == 0);'),
        ('assign RREADY = 0;', 'assign RREADY = (core_phase == 3);'),
        ('core_aw <= 0; core_w <= 0; core_b <= 0;', 'core_ar <= 0; core_r <= 0;'),
    ):
        source = replace_once(source, old, new)
    start = source.index('      if (AWVALID && AWREADY) begin')
    end = source.index('      if (DATA_AWVALID && DATA_AWREADY) begin', start)
    monitor = '''      if (ARVALID && ARREADY) begin
        if (core_ar != 0) $fatal(1, "duplicate core AR");
        core_ar <= core_ar + 1;
      end
      if (RVALID && RREADY) begin
        if (core_r != 0 || RRESP != 2'b10 || RDATA != 32'h11223344)
          $fatal(1, "core R handshake mismatch");
        core_r <= core_r + 1;
      end
'''
    source = source[:start] + monitor + source[end:]
    start = source.index('      if (core_phase == 0 && AWREADY)')
    end = source.index('      if (data_phase == 0 && DATA_AWREADY)', start)
    progress = '''      if (core_phase == 0 && ARREADY) core_phase <= 1;
      else if (core_phase == 1 && RVALID) begin
        if (RRESP != 2'b10 || RDATA != 32'h11223344)
          $fatal(1, "core R response mismatch");
        core_hold <= 0; core_phase <= 2;
      end else if (core_phase == 2) begin
        if (!RVALID || RRESP != 2'b10 || RDATA != 32'h11223344)
          $fatal(1, "core R not held");
        if (core_hold == 2) core_phase <= 3;
        else core_hold <= core_hold + 1;
      end else if (core_phase == 3 && RVALID && RREADY)
        core_phase <= 4;
'''
    source = source[:start] + progress + source[end:]
    assert source.count('DATA_BRESP != 0') == 3
    source = source.replace('DATA_BRESP != 0', "DATA_BRESP != 2'b10")
    source = replace_once(source, 'core_phase == 5 && data_phase == 5',
                          'core_phase == 4 && data_phase == 5')
    source = replace_once(source, 'core_aw != 1 || core_w != 1 || core_b != 1',
                          'core_ar != 1 || core_r != 1')
    source = replace_once(source,
                          'DUAL_SAME_ADDRESS_PROCESSOR_DONE core=1/1/1 data=1/1/1',
                          'DUAL_ERROR_OPPOSITE_PROCESSOR_DONE core_ar/r=1/1 data_aw/w/b=1/1/1')
    return source


def opposite_bench() -> str:
    source = same_address_bench()
    source = replace_once(source, 'logic core_cyc, core_stb, core_we, core_ack = 0;',
                          "logic core_cyc, core_stb, core_we, core_ack = 0, core_err = 0;\n"
                          '  logic [31:0] core_read_word = 0;')
    source = replace_once(source,
                          'logic data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack = 0;',
                          'logic data_mem_cyc, data_mem_stb, data_mem_we, data_mem_ack = 0, data_mem_err = 0;')
    source = replace_once(source, ".core_data_in(32'h0), .core_ack(core_ack),",
                          '.core_data_in(core_read_word), .core_ack(core_ack), .core_err(core_err),')
    source = replace_once(source, '.data_mem_data_in(32\'h0), .data_mem_ack(data_mem_ack)',
                          '.data_mem_data_in(32\'h0), .data_mem_ack(data_mem_ack),\n'
                          '    .data_mem_err(data_mem_err)')
    assert source.count('core_ack <= 0; data_mem_ack <= 0;') == 2
    source = source.replace('core_ack <= 0; data_mem_ack <= 0;',
                            'core_ack <= 0; data_mem_ack <= 0;\n'
                            '      core_err <= 0; data_mem_err <= 0;')
    source = replace_once(source,
        "if (core_requests != 0 || !core_we || core_addr != 32'h1040 ||\n"
        "              core_data_out != 32'h12345678 || core_sel != 4'hE)",
        "if (core_requests != 0 || core_we || core_addr != 32'h1040 ||\n"
        "              core_sel != 4'h0)")
    source = replace_once(source, 'if (core_samples > 2)', 'if (core_samples > 4)')
    source = replace_once(source, 'if (core_samples == 2) core_ack <= 1;',
                          "if (core_samples == 4) begin\n"
                          "          core_read_word <= 32'h11223344;\n"
                          '          core_ack <= 1; core_err <= 1;\n'
                          '        end')
    source = replace_once(source, 'if (data_samples > 4)', 'if (data_samples > 2)')
    source = replace_once(source, 'if (data_samples == 4) data_mem_ack <= 1;',
                          'if (data_samples == 2) begin data_mem_ack <= 1; data_mem_err <= 1; end')
    source = replace_once(source, 'if (rst_n && core_ack) begin',
                          'if (rst_n && core_err && !core_ack) $fatal(1, "orphan core error");\n'
                          '    if (rst_n && data_mem_err && !data_mem_ack) $fatal(1, "orphan data error");\n'
                          '    if (rst_n && core_ack) begin')
    source = replace_once(source, 'DUAL_SAME_ADDRESS_SINK_PASS core=1/1 data=1/1 overlap=1',
                          'DUAL_ERROR_OPPOSITE_SINK_PASS core_read=1/1 data_write=1/1 overlap=1')
    return source


def test_opposite_fixture_and_legacy_bytes(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    core, bench = opposite_core(), opposite_bench()
    assert "assign ARADDR = 32'h00001040;" in core
    assert "assign DATA_AWADDR = 32'h00001040;" in core
    assert "core_sel != 4'h0" in bench
    assert "data_mem_data_out != 32'h89ABCDEF || data_mem_sel != 4'h5" in bench
    assert core.count("RRESP != 2'b10") == 3
    assert core.count("DATA_BRESP != 2'b10") == 3
    test_true_only_error_roles_width_and_legacy_bytes(tmp_path)


def test_selected_dual_error_opposite_once(tmp_path: Path):
    test_opposite_fixture_and_legacy_bytes(tmp_path / 'pure')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'core.sv'
    core.write_text(opposite_core())
    (config / 'fixture.json').write_text(json.dumps({
        'files': ['core.sv'], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True},
        'connections': {name: name for name in PORTS},
    }))
    with mock.patch.object(main, 'process_verilog', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    wrapper = output / 'fixture.sv'
    assert wrapper.read_text().count('.DECOUPLED_WRITE_OPT_IN (1)') == 2
    assert wrapper.read_text().count('.wb_err_i             (core_err)') == 1
    assert wrapper.read_text().count('.wb_err_i             (data_mem_err)') == 1
    bench = tmp_path / 'tb.sv'
    bench.write_text(opposite_bench())
    obj = tmp_path / 'obj'
    compile_argv = [verilator, '--binary', '--timing', '--Wno-fatal', '-j', '1',
                    '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
                    str(bench), str(wrapper), str(core),
                    str(ROOT / 'internal/axi4lite_to_wishbone.sv')]
    record = {'config_sha256': hashlib.sha256((config / 'fixture.json').read_bytes()).hexdigest(),
              'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
              'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(),
              'calls': []}
    for index, argv in enumerate((compile_argv, [str(obj / 'Vtb')])):
        metric = tmp_path / f'time_{index}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90 if index == 0 else 10)
        record['calls'].append({
            'argv': argv, 'returncode': result.returncode, 'time': metric.read_text().strip(),
            'stdout': result.stdout[-6000:], 'stderr': result.stderr[-3000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, (result.stdout, result.stderr)
    assert record['calls'][-1]['stdout'].count(
        'DUAL_ERROR_OPPOSITE_PROCESSOR_DONE core_ar/r=1/1 data_aw/w/b=1/1/1') == 1
    assert record['calls'][-1]['stdout'].count(
        'DUAL_ERROR_OPPOSITE_SINK_PASS core_read=1/1 data_write=1/1 overlap=1') == 1
