"""Generated named Single rejects unaligned traffic and recovers on one store."""

import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
from types import SimpleNamespace
from unittest import mock

import pytest

import main
from test_p2c_axi4lite_single_validated import CHANNELS, EXPECTED


ROOT = Path(__file__).resolve().parents[1]
VHDL_FEATURE_CANDIDATE = 'bf0a1140f237cccc2c21e24e116bfa776be66cbebd0fbd753e5d7ea668911e37'


@pytest.mark.parametrize('is_vhdl', [False, True])
def test_public_named_single_alignment_guard(tmp_path: Path, is_vhdl: bool):
    mem = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert mem and int(mem.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage('/tmp').free >= 4 * 1024**3
    suffix = 'vhd' if is_vhdl else 'sv'
    fixture = ROOT / f'core/fixtures/axi4lite_align_guard_core.{suffix}'
    bench = ROOT / f'core/fixtures/axi4lite_align_guard_tb.{suffix}'
    adapter = ROOT / f'internal/axi4lite_to_wishbone.{suffix}'
    source = tmp_path / 'source'
    config = tmp_path / 'config'
    output = tmp_path / 'output'
    build = tmp_path / 'build'
    for directory in (source, config, build):
        directory.mkdir()
    selected = source / f'fixture_core.{suffix}'
    selected.write_bytes(fixture.read_bytes())
    (config / 'fixture.json').write_text(json.dumps({
        'files': [selected.name], 'top_module': 'fixture_core',
        'interface': {
            'bus_type': 'AXI-Lite', 'memory_interface': 'Single',
            'decoupled_write_opt_in': True,
            'axi4lite_capability_profile': 'lite32-serial-okay-cancel-v1',
        },
        'connections': {name: name for name in CHANNELS},
    }))
    observer = 'core.axi4lite_selected_observation.observe_selected_axi4lite_single'
    process = 'process_vhdl' if is_vhdl else 'process_verilog'
    with mock.patch(observer, return_value=SimpleNamespace(status='admitted')), \
            mock.patch.object(main, process, return_value=(
                selected.read_text(), [], [], [str(selected)])), \
            mock.patch.object(main, 'simulate_to_check'):
        main.build_wrapper(str(config), 'fixture', 10, 'unused',
                           str(source), str(output), False, False,
                           require_selected_p2b_binding=True)
    candidate = output / f'fixture.{suffix}'
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == (
        VHDL_FEATURE_CANDIDATE if is_vhdl else EXPECTED)
    assert candidate.read_text().count('SINGLE_ALIGNED_ADDR_GUARD') == 1

    if is_vhdl:
        commands = [
            ['ghdl', '-a', '--std=08', f'--workdir={build}',
             str(adapter), str(selected), str(candidate), str(bench)],
            ['ghdl', '-e', '--std=08', f'--workdir={build}', 'tb'],
            ['ghdl', '-r', '--std=08', f'--workdir={build}', 'tb',
             '--assert-level=error', '--stop-time=500ns'],
        ]
        marker = 'AXI4LITE_VHDL_ALIGN_GUARD_PASS rejected=2 requests=2 acks=2 store=112233d4'
    else:
        obj = build / 'obj'
        commands = [
            ['verilator', '--binary', '--timing', '--Wno-fatal', '-j', '1',
             '-DSIMULATION', '--top-module', 'tb', '--Mdir', str(obj),
             str(bench), str(candidate), str(selected), str(adapter)],
            [str(obj / 'Vtb')],
        ]
        marker = 'AXI4LITE_SV_ALIGN_GUARD_PASS rejected=2 requests=2 acks=2 store=112233d4'
    output_text = ''
    for number, command in enumerate(commands):
        result = subprocess.run(command, cwd=build, capture_output=True,
                                text=True, timeout=180 if number == 0 else 30)
        (build / f'call{number}.log').write_text(
            f'argv={command!r}\nreturncode={result.returncode}\n'
            + result.stdout + result.stderr)
        assert result.returncode == 0, (result.stdout + result.stderr)[-1500:]
        output_text += result.stdout + result.stderr
    assert output_text.count(marker) == 1
    if is_vhdl:
        assert output_text.count('AXI4LITE_VHDL_CORE_DONE') == 1
