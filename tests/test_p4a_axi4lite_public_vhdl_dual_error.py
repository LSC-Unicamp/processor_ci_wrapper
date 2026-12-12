"""Selected public VHDL dual error ACKs, with independent role sinks."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import main
from test_p4a_axi4lite_generated_vhdl_core_smoke import PORTS
from test_p4a_axi4lite_public_vhdl_dual_active import active_bench, active_core, replace_once
from test_p4a_axi4lite_public_vhdl_dual_optin import DATA_PORTS, _render


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': 'ebb3fae15b18d0b6bc5cafac12e9c774f4faa3b32059707c0916e5d4b8c0200c',
    'core/make_wrapper.py': '08453d2ad1d3738f0c703fdf8875d4a1c191ecad60817f73e6cc85e138cd6be8',
    'core/bus_defines.py': 'e114b56cf7fe842db75d77e449ccaf86142dea69da5366390824610910aec7a5',
    'internal/axi4lite_to_wishbone.vhd': '5bc44e0de92a13abe76556ef1df5cb3be43ea0835abec34ffb092f7a025c440b',
    'templates/wrapper_vhdl.j2': '178b0f999f5a27f5cd9e368e87213c6046af262292f263057f92342f59a5fdf3',
    'tests/test_p4a_axi4lite_public_vhdl_dual_active.py': 'da9c88e340bc8f427acc4a73dde49bbf7be81b3fa113e6a6816cca1d0eb300e0',
}


def error_core() -> str:
    text = active_core()
    for old, new in (
        ('assert BRESP = "00"', 'assert BRESP = "10"'),
        ('and BRESP = "00"', 'and BRESP = "10"'),
        ('and RRESP = "00"', 'and RRESP = "10"'),
        ('DATA_RRESP = "00"', 'DATA_RRESP = "10"'),
    ):
        assert old in text
        text = text.replace(old, new)
    return text


def error_bench() -> str:
    text = active_bench()
    text = replace_once(text, "signal core_ack : std_logic := '0';",
                        "signal core_ack : std_logic := '0';\n  signal core_err : std_logic := '0';")
    text = replace_once(text, "signal data_mem_ack : std_logic := '0';",
                        "signal data_mem_ack : std_logic := '0';\n  signal data_mem_err : std_logic := '0';")
    text = replace_once(text, 'core_ack => core_ack,', 'core_ack => core_ack, core_err => core_err,')
    text = replace_once(text, 'data_mem_ack => data_mem_ack',
                        'data_mem_ack => data_mem_ack, data_mem_err => data_mem_err')
    assert text.count("core_ack <= '0';") == 2
    text = text.replace("core_ack <= '0';", "core_ack <= '0'; core_err <= '0';")
    text = replace_once(text, "core_ack <= '1';", "core_ack <= '1'; core_err <= '1';")
    assert text.count("data_mem_ack <= '0';") == 2
    text = text.replace("data_mem_ack <= '0';", "data_mem_ack <= '0'; data_mem_err <= '0';")
    text = replace_once(text, "data_mem_ack <= '1';", "data_mem_ack <= '1'; data_mem_err <= '1';")
    text = replace_once(text, 'GENERATED_VHDL_DUAL_ACTIVE_PASS',
                        'GENERATED_VHDL_DUAL_ERROR_PASS')
    return text


def test_true_only_error_ports_and_legacy_bytes(tmp_path: Path):
    base = {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual'}
    omitted = _render(tmp_path / 'omitted', base)
    explicit_false = _render(tmp_path / 'false', {**base, 'decoupled_write_opt_in': False})
    selected = _render(tmp_path / 'selected', {**base, 'decoupled_write_opt_in': True}).decode()
    assert omitted == explicit_false
    assert b'core_err' not in omitted and b'data_mem_err' not in omitted
    assert selected.count('wb_err_i => core_err') == 1
    assert selected.count('wb_err_i => data_mem_err') == 1
    assert re.search(r'core_err\s+: in\s+std_logic', selected)
    assert re.search(r'data_mem_err\s+: in\s+std_logic', selected)
    assert re.search(r"core_err\s+: in\s+std_logic := '0'", selected)
    assert re.search(r"data_mem_err\s+: in\s+std_logic := '0'", selected)
    core, bench = error_core(), error_bench()
    assert core.count('BRESP = "10"') == 2
    assert core.count('RRESP = "10"') == 3
    assert 'core_err => core_err' in bench and 'data_mem_err => data_mem_err' in bench


def test_selected_dual_error_generated_wrapper_once(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    ghdl = shutil.which('ghdl')
    assert ghdl
    source, config, output = (tmp_path / name for name in ('source', 'config', 'output'))
    source.mkdir(); config.mkdir()
    core = source / 'fixture_core.vhd'
    core.write_text(error_core())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [core.name], 'top_module': 'fixture_core',
        'interface': {'bus_type': 'AXI-Lite', 'memory_interface': 'Dual',
                      'decoupled_write_opt_in': True},
        'connections': {name: name for name in PORTS + DATA_PORTS},
    }))
    with mock.patch.object(main, 'process_vhdl', return_value=(
            core.read_text(), [], [], [str(core)])), \
            mock.patch.object(main, 'simulate_to_check') as validator:
        main.build_wrapper(str(config), 'fixture', 10, 'unused', str(source),
                           str(output), False, False)
    validator.assert_called_once()
    wrapper = output / 'fixture.vhd'
    assert wrapper.read_text().count('DECOUPLED_WRITE_OPT_IN => true') == 2
    assert wrapper.read_text().count('wb_err_i => core_err') == 1
    assert wrapper.read_text().count('wb_err_i => data_mem_err') == 1
    bench = tmp_path / 'tb.vhd'
    bench.write_text(error_bench())
    commands = [
        [ghdl, '-a', '--std=08', str(ROOT / 'internal/axi4lite_to_wishbone.vhd'),
         str(core), str(wrapper), str(bench)],
        [ghdl, '-e', '--std=08', 'tb'],
        [ghdl, '-r', '--std=08', 'tb', '--assert-level=error', '--stop-time=290ns'],
    ]
    record = {'source_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
              'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
              'bench_sha256': hashlib.sha256(bench.read_bytes()).hexdigest(), 'calls': []}
    for index, argv in enumerate(commands):
        metric = tmp_path / f'time_{index}.txt'
        result = subprocess.run(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                                 '-o', str(metric), *argv], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90)
        record['calls'].append({
            'argv': argv, 'returncode': result.returncode, 'time': metric.read_text().strip(),
            'stdout': result.stdout[-6000:], 'stderr': result.stderr[-3000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        assert result.returncode == 0, f'GHDL step {index}: {result.stderr} {result.stdout}'
    assert 'GENERATED_VHDL_DUAL_ERROR_PASS' in record['calls'][-1]['stdout']
    assert record['calls'][-1]['stdout'].count('PROCESSOR_AXI_DONE aw=1 w=1 b=1 ar=1 r=1') == 1
    assert record['calls'][-1]['stdout'].count('PROCESSOR_DATA_DONE ar=1 r=1') == 1
