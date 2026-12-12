"""Concurrent same-address core write and data read on selected SV dual route."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_dual_active import PORTS
from test_p4a_axi4lite_public_sv_dual_same_address import (
    replace_once, same_address_bench, same_address_core,
)
from test_p4a_axi4lite_public_sv_dual_optin import test_dual_false_matches_omitted_bytes


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': 'baa7133595622f21855c3aa59b5f43801fac74bf134dc11099a8e19529f10c32',
    'core/make_wrapper.py': 'c26570612315180c5f3c227f7b796c0c8146738278c1679e9c7b5134e1208be2',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'templates/wrapper_sv.j2': 'dcec084933aec5fc3702c62f8e3cc2d21930a48ba5c4404b00bbb1751762a64e',
    'internal/axi4lite_to_wishbone.sv': 'b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a',
    'tests/test_p4a_axi4lite_public_sv_dual_same_address.py':
        '2e121ddedceb0e8f906f929f1704d373be4adcebe15c4752f116e0060389ceff',
}


def write_read_core() -> str:
    source = same_address_core()
    for old, new in (
        ('int data_aw = 0, data_w = 0, data_b = 0;', 'int data_ar = 0, data_r = 0;'),
        ('assign DATA_AWVALID = (data_phase == 0);', 'assign DATA_AWVALID = 0;'),
        ('assign DATA_WVALID = (data_phase == 1);', 'assign DATA_WVALID = 0;'),
        ('assign DATA_BREADY = (data_phase == 4);', 'assign DATA_BREADY = 0;'),
        ('assign DATA_ARADDR = 0;', "assign DATA_ARADDR = 32'h00001040;"),
        ('assign DATA_ARVALID = 0;', 'assign DATA_ARVALID = (data_phase == 0);'),
        ('assign DATA_RREADY = 0;', 'assign DATA_RREADY = (data_phase == 3);'),
        ('data_aw <= 0; data_w <= 0; data_b <= 0;', 'data_ar <= 0; data_r <= 0;'),
    ):
        source = replace_once(source, old, new)
    old_monitor = '''      if (DATA_AWVALID && DATA_AWREADY) begin
        if (data_aw != 0) $fatal(1, "duplicate data AW");
        data_aw <= data_aw + 1;
      end
      if (DATA_WVALID && DATA_WREADY) begin
        if (data_w != 0) $fatal(1, "duplicate data W");
        data_w <= data_w + 1;
      end
      if (DATA_BVALID && DATA_BREADY) begin
        if (data_b != 0 || DATA_BRESP != 0) $fatal(1, "data B mismatch");
        data_b <= data_b + 1;
      end'''
    new_monitor = '''      if (DATA_ARVALID && DATA_ARREADY) begin
        if (data_ar != 0) $fatal(1, "duplicate data AR");
        data_ar <= data_ar + 1;
      end
      if (DATA_RVALID && DATA_RREADY) begin
        if (data_r != 0 || DATA_RRESP != 0 || DATA_RDATA != 32'hCAFEBABE)
          $fatal(1, "data R handshake mismatch");
        data_r <= data_r + 1;
      end'''
    source = replace_once(source, old_monitor, new_monitor)
    start = source.index('      if (data_phase == 0 && DATA_AWREADY)')
    end = source.index('      if (core_phase == 5 && data_phase == 5', start)
    new_progress = '''      if (data_phase == 0 && DATA_ARREADY) data_phase <= 1;
      else if (data_phase == 1 && DATA_RVALID) begin
        if (DATA_RRESP != 0 || DATA_RDATA != 32'hCAFEBABE)
          $fatal(1, "data R response mismatch");
        data_hold <= 0; data_phase <= 2;
      end else if (data_phase == 2) begin
        if (!DATA_RVALID || DATA_RRESP != 0 || DATA_RDATA != 32'hCAFEBABE)
          $fatal(1, "data R not held");
        if (data_hold == 2) data_phase <= 3;
        else data_hold <= data_hold + 1;
      end else if (data_phase == 3 && DATA_RVALID && DATA_RREADY)
        data_phase <= 4;
'''
    source = source[:start] + new_progress + source[end:]
    source = replace_once(source, 'core_phase == 5 && data_phase == 5',
                          'core_phase == 5 && data_phase == 4')
    source = replace_once(source, 'data_aw != 1 || data_w != 1 || data_b != 1',
                          'data_ar != 1 || data_r != 1')
    source = replace_once(source,
                          'DUAL_SAME_ADDRESS_PROCESSOR_DONE core=1/1/1 data=1/1/1',
                          'DUAL_WRITE_READ_PROCESSOR_DONE core_aw/w/b=1/1/1 data_ar/r=1/1')
    return source


def write_read_bench() -> str:
    source = same_address_bench()
    source = replace_once(source, '  int core_samples = 0, data_samples = 0;',
                          "  logic [31:0] data_read_word = 0;\n"
                          '  int core_samples = 0, data_samples = 0;')
    source = replace_once(source, ".data_mem_data_in(32'h0), .data_mem_ack(data_mem_ack)",
                          '.data_mem_data_in(data_read_word), .data_mem_ack(data_mem_ack)')
    source = replace_once(source,
        "if (data_requests != 0 || !data_mem_we || data_mem_addr != 32'h1040 ||\n"
        "              data_mem_data_out != 32'h89ABCDEF || data_mem_sel != 4'h5)",
        "if (data_requests != 0 || data_mem_we || data_mem_addr != 32'h1040 ||\n"
        "              data_mem_sel != 4'h0)")
    source = replace_once(source, 'if (data_samples == 4) data_mem_ack <= 1;',
                          "if (data_samples == 4) begin\n"
                          "          data_read_word <= 32'hCAFEBABE;\n"
                          '          data_mem_ack <= 1;\n'
                          '        end')
    source = replace_once(source, 'DUAL_SAME_ADDRESS_SINK_PASS core=1/1 data=1/1 overlap=1',
                          'DUAL_WRITE_READ_SINK_PASS core_write=1/1 data_read=1/1 overlap=1')
    return source


def test_write_read_fixture_and_legacy_bytes(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    core, bench = write_read_core(), write_read_bench()
    assert "assign AWADDR = 32'h00001040;" in core
    assert "assign DATA_ARADDR = 32'h00001040;" in core
    assert "data_mem_sel != 4'h0" in bench
    assert "core_data_out != 32'h12345678 || core_sel != 4'hE" in bench
    assert "DATA_RDATA != 32'hCAFEBABE" in core
    test_dual_false_matches_omitted_bytes(tmp_path)


def test_selected_dual_write_read_once(tmp_path: Path):
    test_write_read_fixture_and_legacy_bytes(tmp_path / 'pure')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    verilator = shutil.which('verilator')
    assert verilator
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'core.sv'
    core.write_text(write_read_core())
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
    bench = tmp_path / 'tb.sv'
    bench.write_text(write_read_bench())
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
        'DUAL_WRITE_READ_PROCESSOR_DONE core_aw/w/b=1/1/1 data_ar/r=1/1') == 1
    assert record['calls'][-1]['stdout'].count(
        'DUAL_WRITE_READ_SINK_PASS core_write=1/1 data_read=1/1 overlap=1') == 1
