"""Current selected Pico candidate with an independent masked-memory oracle."""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from unittest import mock

import pytest

import main
from core import hdl_process
from core.p4b_generation_profile import PICO_SINGLE
from core.wishbone_response_monitor import monitor, reconcile_accepted
from test_p1b_picorv32_public_generated_single import image_text
from test_p2b_public_typed_sv_direct import _pico_inputs


_CANDIDATE_SHA256 = 'ca6e1c13c2d981184f3708aaa09d7ccac533aec52c53c8b2621a212da86942b7'
_CONFIG_SHA256 = '2f39cae105d644105bb9940363bf0a7fd65526c74e88fbbd03cf63ecbae20518'
_PLAN_SHA256 = '052f65d4e402fd49268a612dc5c2227a8c02f0202b73c6b70e60d63b66da16a5'
_IMAGE_SHA256 = '3151d29731ebef8e61e850f6fc3c12b2f968c5189cd1528d09256fc1a0a3d8f7'


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _startup_edges(vcd: Path) -> list[tuple[int, str, str, str, str]]:
    """Read the top-level reset and bus pins from the same executable run."""
    lines = vcd.read_text().splitlines()
    assert '$timescale 1ps $end' in lines
    scope: list[str] = []
    ids: dict[str, str] = {}
    body = 0
    for body, line in enumerate(lines):
        words = line.split()
        if words[:2] == ['$scope', 'module']:
            scope.append(words[2])
        elif words and words[0] == '$upscope':
            scope.pop()
        elif len(words) >= 6 and words[:3] == ['$var', 'wire', '1'] and scope == ['TOP']:
            if words[4] in {'clk', 'rst_n', 'cyc', 'stb', 'ack'}:
                ids[words[4]] = words[3]
        elif words and words[0] == '$enddefinitions':
            break
    assert set(ids) == {'clk', 'rst_n', 'cyc', 'stb', 'ack'}
    values: dict[str, str] = {}
    changes: dict[int, list[str]] = {}
    now = 0
    for line in lines[body + 1:]:
        if line.startswith('#'):
            now = int(line[1:])
            changes.setdefault(now, [])
        elif line and line[0] in '01':
            changes.setdefault(now, []).append(line)
    edges = []
    previous_clock = None
    for time_ps, events in changes.items():
        for event in events:
            values[event[1:]] = event[0]
        clock = values.get(ids['clk'])
        if clock == '1' and previous_clock != '1':
            edges.append((time_ps, *(values.get(ids[name], '?')
                                     for name in ('rst_n', 'cyc', 'stb', 'ack'))))
        previous_clock = clock
    return edges


@pytest.mark.skipif(os.environ.get('P4B_PICO_CURRENT_MASKED') != '1',
                    reason='requires coordinated Wrapper HDL slot')
def test_current_public_pico_masked_shared_readback(tmp_path: Path):
    available = re.search(r'^MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text(), re.M)
    assert available and int(available.group(1)) >= 12 * 1024 * 1024
    assert shutil.disk_usage(tmp_path).free >= 4 * 1024**3
    config, source, selection, _, _ = _pico_inputs(tmp_path)
    image = tmp_path / 'masked.hex'
    image.write_text(image_text())
    assert _sha(image) == _IMAGE_SHA256
    output = tmp_path / 'output'

    profile = main.build_wrapper(
        str(config), 'pico', 0, 'unused', str(source), str(output), False, False,
        typed_sv_direct=selection, typed_sv_direct_validate=True,
        p4b_profile=PICO_SINGLE,
    )
    candidate = output / 'pico.sv'
    assert candidate.is_file() and _sha(candidate) == _CANDIDATE_SHA256
    assert profile['source_sha256'] == selection.expected_source_sha256
    assert profile['config_sha256'] == _CONFIG_SHA256
    assert profile['plan_sha256'] == _PLAN_SHA256
    assert profile['candidate_sha256'] == _CANDIDATE_SHA256
    assert profile['verified_harness_backing'] == 'single_shared'
    assert profile['cpu_physical_backing'] == 'unknown'
    assert profile['system_endianness'] == 'little'
    assert profile['cpu_reset_polarity'] == 'active_high'
    assert profile['startup_sequence'] == 'rst_n_low_5_rising_edges_then_release'

    calls = []
    original = hdl_process._run_capture

    def capture(argv, cwd, env=None, timeout=None):
        result = original(argv, cwd, env=env, timeout=timeout)
        calls.append((tuple(map(str, argv)), result.returncode, result.stdout, result.stderr))
        return result

    with mock.patch.object(hdl_process, '_run_capture', side_effect=capture), \
         mock.patch.dict(os.environ, {'TRACE_WB_EDGES': '1'}):
        verdict = hdl_process.validate_wrapper_simulation(
            'pico', [str(source / 'picorv32.v')], [],
            wrapper_path=candidate, config_path=config / 'pico.json',
            build_dir=tmp_path / 'masked_build', memory_file=image,
            simulation_cycles=500, timeout=120, second_memory=False,
            validation_backing='single_shared',
        )
    assert verdict['status'] == 'pass', verdict
    assert len(calls) == 2 and all(call[1] == 0 for call in calls)
    assert not any('-DENABLE_SECOND_MEMORY' in arg for arg in calls[0][0])
    stdout = calls[1][2]
    (tmp_path / 'masked.stdout').write_text(stdout)
    (tmp_path / 'masked.stderr').write_text(calls[1][3])
    response = monitor(stdout)
    accepted = reconcile_accepted(stdout)
    assert response.status == 'pass', response
    assert accepted.status == 'pass', accepted
    data_addresses = {0x100, 0x104, 0x3c, 0xfc}
    observed = [(row.we, row.addr, row.wdata if row.we else row.rdata, row.sel)
                for row in response.completions if row.addr in data_addresses]
    assert observed == [
        (False, 0x100, 5, 0),
        (True, 0x104, 0x05050505, 1),
        (False, 0x104, 0xAABBCC05, 0),
        (False, 0x104, 0xAABBCC05, 0),
        (True, 0x3c, 5, 0xf),
        (True, 0xfc, 0xAABBCC05, 0xf),
        (False, 0xfc, 0xAABBCC05, 0),
    ]
    assert [(row.addr, row.rdata) for row in response.completions[:3]] == [
        (0, 0x10000093), (4, 0x0000A103), (8, 0x00208223),
    ]
    trace = tmp_path / 'masked_build/build/top.vcd'
    startup_edges = _startup_edges(trace)
    assert len(startup_edges) >= 6
    assert all(edge[1:] == ('0', '0', '0', '0') for edge in startup_edges[:5])
    assert startup_edges[5][1] == '1'
    assert _sha(candidate) == _CANDIDATE_SHA256
    report = {
        'candidate_sha256': _CANDIDATE_SHA256,
        'image_sha256': _IMAGE_SHA256,
        'profile': profile,
        'validation_status': verdict['status'],
        'validation_backing': verdict.get('validation_machine_profile'),
        'calls': [{'argv': call[0], 'returncode': call[1]} for call in calls],
        'trace_sha256': hashlib.sha256(stdout.encode()).hexdigest(),
        'waveform_sha256': _sha(trace),
        'startup_edges': startup_edges[:6],
        'monitor': asdict(response),
        'accepted': asdict(accepted),
        'observed_data': observed,
    }
    (tmp_path / 'checkpoint.json').write_text(json.dumps(report, indent=2) + '\n')
