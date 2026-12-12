"""Selected dual SV AXI4-Lite same-address role isolation with held responses."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_public_sv_dual_active import (BENCH, CORE, PINS, PORTS)
from test_p4a_axi4lite_public_sv_dual_optin import test_dual_false_matches_omitted_bytes


ROOT = Path(__file__).resolve().parents[1]
ACTIVE_TEST_SHA256 = '166865ec10f1641f7ae7afb245b9851d4def2bd816d5a49193bb1df90247b727'


def replace_once(source: str, old: str, new: str) -> str:
    assert source.count(old) == 1, old
    return source.replace(old, new, 1)


def same_address_core() -> str:
    source = CORE
    source = replace_once(source, "assign DATA_AWADDR = 32'h00002080;",
                          "assign DATA_AWADDR = 32'h00001040;")
    source = replace_once(source, '  bit reported = 0;',
                          '  int core_hold = 0, data_hold = 0;\n  bit reported = 0;')
    source = replace_once(source, 'assign BREADY = (core_phase == 2);',
                          'assign BREADY = (core_phase == 4);')
    source = replace_once(source, 'assign DATA_BREADY = (data_phase == 2);',
                          'assign DATA_BREADY = (data_phase == 4);')
    source = replace_once(source, 'core_phase <= 0; data_phase <= 0;',
                          'core_phase <= 0; data_phase <= 0;\n'
                          '      core_hold <= 0; data_hold <= 0;')
    source = replace_once(source,
        'else if (core_phase == 2 && BVALID) core_phase <= 3;',
        'else if (core_phase == 2 && BVALID) begin\n'
        '        if (BRESP != 0) $fatal(1, "core B response mismatch");\n'
        '        core_hold <= 0; core_phase <= 3;\n'
        '      end else if (core_phase == 3) begin\n'
        '        if (!BVALID || BRESP != 0) $fatal(1, "core B not held");\n'
        '        if (core_hold == 2) core_phase <= 4;\n'
        '        else core_hold <= core_hold + 1;\n'
        '      end else if (core_phase == 4 && BVALID && BREADY) core_phase <= 5;')
    source = replace_once(source,
        'else if (data_phase == 2 && DATA_BVALID) data_phase <= 3;',
        'else if (data_phase == 2 && DATA_BVALID) begin\n'
        '        if (DATA_BRESP != 0) $fatal(1, "data B response mismatch");\n'
        '        data_hold <= 0; data_phase <= 3;\n'
        '      end else if (data_phase == 3) begin\n'
        '        if (!DATA_BVALID || DATA_BRESP != 0) $fatal(1, "data B not held");\n'
        '        if (data_hold == 2) data_phase <= 4;\n'
        '        else data_hold <= data_hold + 1;\n'
        '      end else if (data_phase == 4 && DATA_BVALID && DATA_BREADY) data_phase <= 5;')
    source = replace_once(source, 'if (core_phase == 3 && data_phase == 3 && !reported)',
                          'if (core_phase == 5 && data_phase == 5 && !reported)')
    source = replace_once(source, 'DUAL_PROCESSOR_DONE core=1/1/1 data=1/1/1',
                          'DUAL_SAME_ADDRESS_PROCESSOR_DONE core=1/1/1 data=1/1/1')
    return source


def same_address_bench() -> str:
    source = BENCH
    source = replace_once(source, "data_mem_addr != 32'h2080",
                          "data_mem_addr != 32'h1040")
    source = replace_once(source, '  int core_acks = 0, data_acks = 0;',
                          '  int core_acks = 0, data_acks = 0;\n  bit overlapped = 0;')
    source = replace_once(source, '      core_ack <= 0; data_mem_ack <= 0;\n    end else begin',
                          '      core_ack <= 0; data_mem_ack <= 0;\n'
                          '      overlapped = 0;\n    end else begin')
    source = replace_once(source, '      core_ack <= 0; data_mem_ack <= 0;\n      if (core_cyc',
                          '      core_ack <= 0; data_mem_ack <= 0;\n'
                          '      if (core_cyc && core_stb && data_mem_cyc && data_mem_stb)\n'
                          '        overlapped = 1;\n      if (core_cyc')
    source = replace_once(source, 'if (data_samples > 2)', 'if (data_samples > 4)')
    source = replace_once(source, 'if (data_samples == 2) data_mem_ack <= 1;',
                          'if (data_samples == 4) data_mem_ack <= 1;')
    source = replace_once(source, 'core_acks != 1 || data_acks != 1 ||',
                          'core_acks != 1 || data_acks != 1 || !overlapped ||')
    source = replace_once(source, 'DUAL_SINK_PASS core=1/1 data=1/1',
                          'DUAL_SAME_ADDRESS_SINK_PASS core=1/1 data=1/1 overlap=1')
    return source


def test_same_address_fixture_and_default_bytes(tmp_path: Path):
    assert hashlib.sha256((ROOT / 'tests/test_p4a_axi4lite_public_sv_dual_active.py').read_bytes()).hexdigest() == ACTIVE_TEST_SHA256
    core, bench = same_address_core(), same_address_bench()
    assert "assign AWADDR = 32'h00001040;" in core
    assert "assign DATA_AWADDR = 32'h00001040;" in core
    assert "core_data_out != 32'h12345678 || core_sel != 4'hE" in bench
    assert "data_mem_data_out != 32'h89ABCDEF || data_mem_sel != 4'h5" in bench
    assert 'if (data_samples == 4) data_mem_ack <= 1;' in bench
    test_dual_false_matches_omitted_bytes(tmp_path)


def test_selected_same_address_dual_once(tmp_path: Path):
    test_same_address_fixture_and_default_bytes(tmp_path / 'pure')
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    verilator = shutil.which('verilator')
    assert verilator
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'core.sv'
    core.write_text(same_address_core())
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
    bench.write_text(same_address_bench())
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
        'DUAL_SAME_ADDRESS_PROCESSOR_DONE core=1/1/1 data=1/1/1') == 1
    assert record['calls'][-1]['stdout'].count(
        'DUAL_SAME_ADDRESS_SINK_PASS core=1/1 data=1/1 overlap=1') == 1
