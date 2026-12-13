"""Pinned generated SV Dual validator with bundled delayed cancellation sink."""

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

import main
from core import hdl_process
from test_p4a_axi4lite_public_sv_dual_active import CORE, PORTS


ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'main.py': '0cdae95ff3c5a39be520548c0d291517bd0ef7b600799d6fe4af1d6ede906653',
    'core/hdl_process.py': '3d2dbf3afd80c8138a073df88eff12d7939e4fe4a3cdeec556e2f93acdbed23e',
    'internal/memory.sv': 'eb742c59324e1ac6435ce8bc1cea5055eb83f79a443f65b7293c5fd82bc2ad4a',
    'internal/verification_top.sv': '3b86c2f115d5dfde03dd95c5989a10554881880dcd501fa625810c685eb389bb',
    'internal/soc_main.cpp': '335099464f72ea92b2e11945ae734e45fc5ec2bb0e5fb681dd15643b88cdc03d',
    'internal/axi4lite_to_wishbone.sv': 'b46f53fdbff6e00e9efca79e4ff133e2aa40dc9adb90ef997b33b10634d4a80a',
    'tests/test_p4a_axi4lite_public_sv_dual_active.py':
        '0b293951f725e0731cf09fd02321a3dab9cdd504b953ae07c3923e2266a8a37b',
}


def fixture_core() -> str:
    result = CORE
    for old, new in (
        ("assign AWADDR = 32'h00001040;", "assign AWADDR = 32'h00000040;"),
        ("assign DATA_AWADDR = 32'h00002080;", "assign DATA_AWADDR = 32'h0000003C;"),
        ("assign DATA_WDATA = 32'h89ABCDEF;", "assign DATA_WDATA = 32'h00000005;"),
        ("assign DATA_WSTRB = 4'h5;", "assign DATA_WSTRB = 4'hF;"),
    ):
        assert result.count(old) == 1, old
        result = result.replace(old, new, 1)
    return result


def generated_wrapper(root: Path) -> tuple[Path, Path]:
    source, config, output = (root / name for name in ('source', 'config', 'output'))
    source.mkdir(parents=True); config.mkdir()
    core = source / 'core.sv'
    core.write_text(fixture_core())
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
    assert validator.call_args.kwargs['sv_dual_bundled_sink_contract'] is True
    return core, output / 'fixture.sv'


def test_manual_sink_macro_fails_closed(tmp_path: Path):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    for contract in (False, True):
        for source_name, flags in (
            ('extra_flags', ['-DWRAPPER_SV_DUAL_CANCEL_SINK']),
            ('extra_flags', ['-D', 'WRAPPER_SV_DUAL_CANCEL_SINK']),
            ('extra_flags', ['+define+WRAPPER_SV_DUAL_CANCEL_SINK']),
            ('include_flags', ['-UWRAPPER_SV_DUAL_CANCEL_SINK']),
        ):
            kwargs = {'extra_flags': [], 'include_flags': [],
                      'sv_dual_bundled_sink_contract': contract,
                      'build_dir': tmp_path / 'rejected'}
            kwargs[source_name] = flags
            with pytest.raises(ValueError, match='must not select'):
                hdl_process.validate_wrapper_simulation('fixture', [], **kwargs)
            assert not (tmp_path / 'rejected').exists()
    core, wrapper = generated_wrapper(tmp_path / 'selected')
    with mock.patch.object(hdl_process, '_run_capture') as compile_call:
        for contract in (False, True):
            with pytest.raises(ValueError, match='response file could hide'):
                hdl_process.validate_wrapper_simulation(
                    'fixture', [str(core)], [], wrapper_path=str(wrapper),
                    second_memory=True, sv_dual_bundled_sink_contract=contract,
                    extra_flags=['-f', 'hidden.f'], build_dir=tmp_path / 'hidden')
        compile_call.assert_not_called()
    with mock.patch.object(hdl_process, '_run_capture') as compile_call:
        core.write_text(core.read_text() + '\n`define WRAPPER_SV_DUAL_CANCEL_SINK 1\n')
        with pytest.raises(ValueError, match='macro occurs in selected source'):
            hdl_process.validate_wrapper_simulation(
                'fixture', [str(core)], [], wrapper_path=str(wrapper),
                second_memory=True, sv_dual_bundled_sink_contract=True,
                build_dir=tmp_path / 'source_macro')
        core.write_text(core.read_text().split('`define WRAPPER_SV_DUAL_CANCEL_SINK')[0])
        core.write_text(core.read_text() + '\n`include "hidden.svh"\n')
        with pytest.raises(ValueError, match='cannot audit an included header'):
            hdl_process.validate_wrapper_simulation(
                'fixture', [str(core)], [], wrapper_path=str(wrapper),
                second_memory=True, sv_dual_bundled_sink_contract=True,
                build_dir=tmp_path / 'header_macro')
        core.write_text(fixture_core())
        with pytest.raises(ValueError, match='does not accept caller include flags'):
            hdl_process.validate_wrapper_simulation(
                'fixture', [str(core)], ['-I/tmp/unchecked'], wrapper_path=str(wrapper),
                second_memory=True, sv_dual_bundled_sink_contract=True,
                build_dir=tmp_path / 'include_flag')
        with pytest.raises(ValueError, match='accepts only a positive ACK delay flag'):
            hdl_process.validate_wrapper_simulation(
                'fixture', [str(core)], [], wrapper_path=str(wrapper),
                second_memory=True, sv_dual_bundled_sink_contract=True,
                extra_flags=['-DMANUAL_DEFINE=1'], build_dir=tmp_path / 'other_macro')
        compile_call.assert_not_called()


def test_selected_generated_dual_validator_once(tmp_path: Path, monkeypatch):
    for relative, expected in PINS.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) * 1024 >= 12 * 1024**3
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    assert shutil.which('verilator')
    core, wrapper = generated_wrapper(tmp_path / 'generated')
    record = {
        'core_sha256': hashlib.sha256(core.read_bytes()).hexdigest(),
        'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        'calls': [],
    }
    original = hdl_process._run_capture
    def measured(argv, cwd, env=None, timeout=None):
        index = len(record['calls'])
        metric = tmp_path / f'time_{index}.txt'
        result = original(['/usr/bin/time', '-f', 'elapsed_s=%e peak_rss_kib=%M',
                           '-o', str(metric), *argv], cwd, env=env, timeout=timeout)
        record['calls'].append({
            'argv': argv, 'returncode': result.returncode,
            'time': metric.read_text().strip() if metric.exists() else '',
            'stdout': result.stdout[-30000:], 'stderr': result.stderr[-3000:],
            'scratch_bytes': sum(p.stat().st_size for p in tmp_path.rglob('*') if p.is_file()),
        })
        (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
        return result
    monkeypatch.setenv('TRACE_WB_EDGES', '1')
    with mock.patch.object(hdl_process, '_run_capture', side_effect=measured):
        outcome = hdl_process.validate_wrapper_simulation(
            'fixture', [str(core)], [], wrapper_path=str(wrapper),
            second_memory=True, data_memory_width=32,
            extra_flags=['-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=3'],
            build_dir=tmp_path / 'validation', simulation_cycles=120,
            timeout=90, sv_dual_bundled_sink_contract=True)
    record['outcome'] = outcome
    (tmp_path / 'checkpoint.json').write_text(json.dumps(record, indent=2) + '\n')
    assert len(record['calls']) == 2
    assert record['calls'][0]['argv'].count('-DWRAPPER_SV_DUAL_CANCEL_SINK') == 1
    assert record['calls'][0]['argv'].count('-DWRAPPER_MEMORY_ACK_DELAY_CYCLES=3') == 1
    assert outcome['status'] == 'pass' and outcome['signature_found'] is True, outcome
    edge_lines = [line.split(',') for line in record['calls'][1]['stdout'].splitlines()
                  if line.startswith('WB_EDGE:')]
    accepted = [parts for parts in edge_lines if parts[1:5] == ['1', '1', '1', '1']]
    core_writes = [p for p in accepted if p[0] == 'WB_EDGE:core' and p[5] == '1'
                   and p[6] == '0x00000040' and p[7] == '0xE'
                   and p[8] == '0x12345678']
    data_writes = [p for p in accepted if p[0] == 'WB_EDGE:data_mem' and p[5] == '1'
                   and p[6] == '0x0000003C' and p[7] == '0xF'
                   and p[8] == '0x00000005']
    assert len(core_writes) == len(data_writes) == 1, accepted
